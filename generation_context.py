"""Fit ranked evidence to the exact rendered prompt and backend token budget."""

from dataclasses import dataclass

from generation import GenerationRequest


@dataclass(frozen=True)
class ContextSelection:
    request: GenerationRequest | None
    prompt_tokens: int
    dropped_ids: tuple[str, ...]


def select_context(question, ranked_chunks, timeout_seconds, output_tokens, context_limit,
                   *, render, count_tokens):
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
        trial = (*selected, chunk)
        tokens = count_tokens(render(question, trial))
        if tokens + output_tokens <= context_limit:
            selected.append(chunk)
            prompt_tokens = tokens
        else:
            dropped.append(chunk.id)
    request = (GenerationRequest(question, tuple(selected), timeout_seconds, output_tokens)
               if selected else None)
    return ContextSelection(request, prompt_tokens, tuple(dropped))
