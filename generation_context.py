"""Fit ranked evidence to the exact rendered prompt and backend token budget."""

from dataclasses import dataclass

from generation import GenerationRequest


@dataclass(frozen=True)
class ContextSelection:
    request: GenerationRequest | None
    prompt_tokens: int
    dropped_ids: tuple[str, ...]


def select_context(question, ranked_chunks, timeout_seconds, output_tokens, context_limit,
                   *, render, count_tokens, group_for=None, max_evidence=None):
    if (not question.strip() or type(output_tokens) is not int or output_tokens < 1
            or type(context_limit) is not int or context_limit < 1):
        raise ValueError("invalid generation context limits or question")
    seen, selected, dropped = set(), [], []
    prompt_tokens = count_tokens(render(question, ()))
    if prompt_tokens + output_tokens > context_limit:
        raise ValueError("question and output reservation exceed context limit")
    for chunk in ranked_chunks:
        if chunk.id in seen:
            continue
        seen.add(chunk.id)
        group = (chunk,) if group_for is None else group_for(chunk)
        if not group:
            dropped.append(chunk.id)
            continue
        selected_ids = {c.id for c in selected}
        additions = tuple(c for c in group if c.id not in selected_ids)
        trial = (*selected, *additions)
        if max_evidence is not None and len(trial) > max_evidence:
            dropped.append(chunk.id)
            continue
        tokens = count_tokens(render(question, trial))
        if tokens + output_tokens <= context_limit:
            selected.extend(additions)
            prompt_tokens = tokens
        else:
            dropped.append(chunk.id)
    request = (GenerationRequest(question, tuple(selected), timeout_seconds, output_tokens)
               if selected else None)
    return ContextSelection(request, prompt_tokens, tuple(dropped))


def select_local_context(llm, question, ranked_chunks, *, multi=False, focused=False):
    """Use the tokenizer and context limit of the actual local backend."""
    from local_rag import render_evidence_prompt
    from table_context import HEADER, ROW, LEGACY, role, header_map, linked_header

    ranked = tuple(ranked_chunks)
    headers = header_map(ranked)

    def group_for(chunk):
        kind = role(chunk)
        if kind == LEGACY:
            return ()
        if kind == ROW:
            header = linked_header(chunk, headers)
            return (header, chunk) if header is not None else ()
        return (chunk,)

    return select_context(
        question, (c for c in ranked if role(c) != HEADER), 30, 16 if multi else 8, llm.n_ctx(),
        render=lambda q, chunks: render_evidence_prompt(q, [(chunk, 0) for chunk in chunks],
                                                        multi=multi, focused=focused),
        count_tokens=lambda prompt: len(llm.tokenize(prompt.encode(), special=True)),
        group_for=group_for, max_evidence=9,
    )
