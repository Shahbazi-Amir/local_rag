"""Research-only local extractive QA span contract; no model or network at import.

The null margin is a model score difference, not a probability or entailment.
Offsets always refer to the unmodified candidate quote, never tokenizer text.
"""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class SpanProposal:
    start: int
    end: int
    text: str
    margin: float


def best_span(text, offsets, sequence_ids, starts, ends, *, context_sequence, cls_index,
              prefix_length=0, max_answer_tokens=24):
    """Choose one bounded contiguous span from the actual source, excluding title/question.

    prefix_length is length of optional actual source title + separator in model
    context. It is not part of the cited quote. Reject malformed or nonfinite
    logits, and never allow the answer to cross the prefix or special tokens.
    """
    size=len(offsets)
    if (not size or not size==len(sequence_ids)==len(starts)==len(ends)
            or type(cls_index) is not int or not 0<=cls_index<size
            or sequence_ids[cls_index] is not None
            or type(prefix_length) is not int or prefix_length<0
            or type(max_answer_tokens) is not int or not 1<=max_answer_tokens<=64
            or context_sequence not in (0,1)
            or any(not isfinite(float(v)) for v in [*starts,*ends])):
        raise ValueError("invalid_qa_logits_or_offsets")
    null=float(starts[cls_index])+float(ends[cls_index])
    best=None
    for i,seq in enumerate(sequence_ids):
        if seq!=context_sequence:
            continue
        lo,hi=offsets[i]
        if not (type(lo) is int and type(hi) is int and prefix_length<=lo<hi<=prefix_length+len(text)):
            continue
        last=hi
        for j in range(i,min(size,i+max_answer_tokens)):
            if sequence_ids[j]!=context_sequence:
                break
            left,right=offsets[j]
            if not (type(left) is int and type(right) is int and prefix_length<=left<right<=prefix_length+len(text)
                    and left>=lo and right>=last):
                break
            last=right
            start,end=lo-prefix_length,right-prefix_length
            span=text[start:end]
            if not span.strip():
                continue
            margin=float(starts[i])+float(ends[j])-null
            key=(margin,-(end-start),-start)
            if best is None or key>best[0]:
                best=(key,SpanProposal(start,end,span,margin))
    return best[1] if best else None


def select_proposal(proposals, threshold):
    """Select the highest span-null margin, or abstain; ties use candidate order."""
    if threshold is not None and (not isfinite(threshold) or threshold<0):
        raise ValueError("invalid_qa_threshold")
    if threshold is None:
        return None
    ranked=sorted(((i,p) for i,p in enumerate(proposals) if p is not None),
                  key=lambda row:(-row[1].margin,row[0]))
    return ranked[0] if ranked and ranked[0][1].margin>threshold else None


def source_range(chunk, proposal):
    """Return exact range in the existing witness coordinate system."""
    if (not isinstance(proposal,SpanProposal) or not 0<=proposal.start<proposal.end<=len(chunk.quote)
            or chunk.quote[proposal.start:proposal.end]!=proposal.text
            or chunk.end-chunk.start!=len(chunk.quote)):
        raise ValueError("qa_span_not_in_witness")
    return chunk.start+proposal.start,chunk.start+proposal.end
