"""Bounded recognition of a symbolic callback in an enclosing source call."""

import re

# Unsupported lexical forms (including directives, interpolated/verbatim strings
# and incomplete comments) stop recognition before they can change token roles.
_TOKEN = re.compile(
    r'\s+|//[^\n]*(?=\n)|/\*[\s\S]*?\*/|"(?:[^"\\\r\n]|\\.)*"|'
    r"'(?:[^'\\\r\n]|\\.)'|[A-Za-z_][A-Za-z0-9_]*|[0-9]+|"
    r"[(){}\[\].,:;=+<>!?&|*%~-]|/(?![*/])"
)
_NAMESPACE = re.compile(r"\bnamespace [A-Za-z_]\w*(?: \. [A-Za-z_]\w*)* [;{]")
_TYPE = re.compile(r"\b(?:class|struct|record) [A-Za-z_]\w*")


def inside_callback_arguments(lines: tuple[str, ...], start: int) -> bool:
    """Require a source declaration and an open call argument at this line."""

    if not 1 < start <= 2048:
        return False
    prefix = "\n".join(lines[: start - 1]) + "\n"
    if len(prefix) > 32_768 or re.search(r"\r(?!\n)|[\x85\u2028\u2029]", prefix):
        return False
    tokens: list[str] = []
    groups: list[tuple[str, bool]] = []
    closing = {")": "(", "}": "{", "]": "["}
    cursor = 0
    while cursor < len(prefix):
        token = _TOKEN.match(prefix, cursor)
        if token is None or prefix.startswith('"""', cursor):
            return False
        word = token[0]
        cursor = token.end()
        if word.isspace() or word.startswith(("//", "/*")):
            continue
        if word.startswith(('"', "'")):
            word = "<literal>"
        if word in ("(", "{", "["):
            # A member invocation supplies a positive call role. Grouping and
            # control-flow parentheses alone cannot establish that role.
            member_call = (
                word == "(" and len(tokens) >= 3 and tokens[-2] == "." and tokens[-1].isidentifier()
            )
            groups.append((word, member_call))
        elif word in closing and (not groups or groups.pop()[0] != closing[word]):
            return False
        tokens.append(word)
    declaration = " ".join(tokens)
    return bool(
        tokens
        and tokens[0] in ("namespace", "using")
        and groups
        and groups[-1][1]
        and tokens[-1] in ("(", ",")
        and _NAMESPACE.search(declaration)
        and _TYPE.search(declaration)
    )
