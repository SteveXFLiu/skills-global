#!/usr/bin/env python3
"""
Quick validation script for skills - minimal version with stdlib YAML fallback.
"""

import re
import sys
from pathlib import Path

try:
    import yaml  # type: ignore
except ModuleNotFoundError:
    yaml = None


class SimpleYAMLError(ValueError):
    """Raised when the stdlib fallback YAML frontmatter parser hits invalid syntax."""


def _unquote_yaml_scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        inner = value[1:-1]
        if value[0] == '"':
            inner = (
                inner.replace('\\"', '"')
                .replace("\\n", "\n")
                .replace("\\t", "\t")
                .replace("\\\\", "\\")
            )
        else:
            inner = inner.replace("''", "'")
        return inner
    return value


def _parse_simple_yaml(frontmatter_text: str) -> dict:
    """Parse common YAML frontmatter constructs using only the Python stdlib.

    Supports top-level key/value scalars, quoted strings, folded/literal block
    scalars (>, >-, |, |-), simple lists, and single-level nested mappings
    (e.g. `metadata:`).
    """
    lines = frontmatter_text.splitlines()
    data: dict = {}
    i = 0
    n = len(lines)

    while i < n:
        raw_line = lines[i]
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue

        if raw_line[0] in (" ", "\t"):
            raise SimpleYAMLError(f"Unexpected indentation at line {i + 1}: {raw_line!r}")

        if ":" not in raw_line:
            raise SimpleYAMLError(f"Expected 'key: value' mapping at line {i + 1}: {raw_line!r}")

        key, rest = raw_line.split(":", 1)
        key = key.strip()
        if not key:
            raise SimpleYAMLError(f"Empty key at line {i + 1}")

        value_str = rest.strip()

        # Block scalar (>, >-, |, |-)
        if value_str in (">", ">-", "|", "|-", ">+", "|+"):
            is_folded = value_str.startswith(">")
            chomp = "strip" if value_str.endswith("-") else ("keep" if value_str.endswith("+") else "clip")
            i += 1
            block_lines: list[str] = []
            block_indent: int | None = None
            while i < n:
                ln = lines[i]
                if not ln.strip():
                    block_lines.append("")
                    i += 1
                    continue
                indent = len(ln) - len(ln.lstrip(" \t"))
                if indent == 0:
                    break
                if block_indent is None:
                    block_indent = indent
                block_lines.append(ln[min(indent, block_indent):])
                i += 1

            while block_lines and block_lines[-1] == "" and chomp != "keep":
                block_lines.pop()

            if is_folded:
                paragraphs: list[str] = []
                current_para: list[str] = []
                for bl in block_lines:
                    if bl == "":
                        if current_para:
                            paragraphs.append(" ".join(current_para))
                            current_para = []
                        else:
                            paragraphs.append("")
                    else:
                        current_para.append(bl.strip())
                if current_para:
                    paragraphs.append(" ".join(current_para))
                result = "\n".join(paragraphs)
            else:
                result = "\n".join(block_lines)

            if chomp == "clip" and result:
                result += "\n"
            data[key] = result
            continue

        # Nested block (mapping or list)
        if value_str == "":
            i += 1
            nested_lines: list[str] = []
            while i < n:
                ln = lines[i]
                if not ln.strip() or ln.strip().startswith("#"):
                    i += 1
                    continue
                if ln[0] not in (" ", "\t"):
                    break
                nested_lines.append(ln)
                i += 1

            if not nested_lines:
                data[key] = ""
            elif all(nl.lstrip().startswith("- ") or nl.lstrip() == "-" for nl in nested_lines):
                data[key] = [
                    _unquote_yaml_scalar(nl.lstrip()[1:].strip())
                    for nl in nested_lines
                ]
            else:
                nested_map: dict = {}
                for nl in nested_lines:
                    ns = nl.strip()
                    if ":" not in ns:
                        raise SimpleYAMLError(f"Invalid nested entry under '{key}': {nl!r}")
                    nk, nv = ns.split(":", 1)
                    nested_map[nk.strip()] = _unquote_yaml_scalar(nv)
                data[key] = nested_map
            continue

        # Inline list [a, b]
        if value_str.startswith("[") and value_str.endswith("]"):
            inner = value_str[1:-1].strip()
            data[key] = [_unquote_yaml_scalar(item) for item in inner.split(",") if item.strip()] if inner else []
            i += 1
            continue

        # Plain or quoted scalar (handle multiline plain continuation lines)
        scalar_parts = [value_str]
        i += 1
        while i < n and lines[i] and lines[i][0] in (" ", "\t"):
            cont = lines[i].strip()
            if cont and not cont.startswith("#"):
                scalar_parts.append(cont)
            i += 1
        joined = " ".join(scalar_parts)
        data[key] = _unquote_yaml_scalar(joined)

    return data


def _load_frontmatter(frontmatter_text: str):
    if yaml is not None:
        return yaml.safe_load(frontmatter_text)
    return _parse_simple_yaml(frontmatter_text)


def validate_skill(skill_path):
    """Basic validation of a skill."""
    skill_path = Path(skill_path)

    # Check SKILL.md exists
    skill_md = skill_path / "SKILL.md"
    if not skill_md.exists():
        return False, "SKILL.md not found"

    # Read and validate frontmatter
    content = skill_md.read_text(encoding="utf-8")
    if not content.startswith("---"):
        return False, "No YAML frontmatter found"

    # Extract frontmatter
    match = re.match(r"^---\r?\n(.*?)\r?\n---", content, re.DOTALL)
    if not match:
        return False, "Invalid frontmatter format"

    frontmatter_text = match.group(1)

    # Parse YAML frontmatter
    try:
        frontmatter = _load_frontmatter(frontmatter_text)
        if not isinstance(frontmatter, dict):
            return False, "Frontmatter must be a YAML dictionary"
    except Exception as e:
        return False, f"Invalid YAML in frontmatter: {e}"

    # Define allowed properties
    ALLOWED_PROPERTIES = {"name", "description", "license", "allowed-tools", "metadata", "compatibility"}

    # Check for unexpected properties (excluding nested keys under metadata)
    unexpected_keys = set(frontmatter.keys()) - ALLOWED_PROPERTIES
    if unexpected_keys:
        return False, (
            f"Unexpected key(s) in SKILL.md frontmatter: {', '.join(sorted(unexpected_keys))}. "
            f"Allowed properties are: {', '.join(sorted(ALLOWED_PROPERTIES))}"
        )

    # Check required fields
    if "name" not in frontmatter:
        return False, "Missing 'name' in frontmatter"
    if "description" not in frontmatter:
        return False, "Missing 'description' in frontmatter"

    # Extract name for validation
    name = frontmatter.get("name", "")
    if not isinstance(name, str):
        return False, f"Name must be a string, got {type(name).__name__}"
    name = name.strip()
    if name:
        # Check naming convention (kebab-case: lowercase with hyphens)
        if not re.match(r"^[a-z0-9-]+$", name):
            return False, f"Name '{name}' should be kebab-case (lowercase letters, digits, and hyphens only)"
        if name.startswith("-") or name.endswith("-") or "--" in name:
            return False, f"Name '{name}' cannot start/end with hyphen or contain consecutive hyphens"
        # Check name length (max 64 characters per spec)
        if len(name) > 64:
            return False, f"Name is too long ({len(name)} characters). Maximum is 64 characters."
    else:
        return False, "Name cannot be empty"

    # Extract and validate description
    description = frontmatter.get("description", "")
    if not isinstance(description, str):
        return False, f"Description must be a string, got {type(description).__name__}"
    description = description.strip()
    if description:
        # Check for angle brackets
        if "<" in description or ">" in description:
            return False, "Description cannot contain angle brackets (< or >)"
        # Check description length (max 1024 characters per spec)
        if len(description) > 1024:
            return False, f"Description is too long ({len(description)} characters). Maximum is 1024 characters."
    else:
        return False, "Description cannot be empty"

    # Validate compatibility field if present (optional)
    compatibility = frontmatter.get("compatibility", "")
    if compatibility:
        if not isinstance(compatibility, str):
            return False, f"Compatibility must be a string, got {type(compatibility).__name__}"
        if len(compatibility) > 500:
            return False, f"Compatibility is too long ({len(compatibility)} characters). Maximum is 500 characters."

    return True, "Skill is valid!"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python3 quick_validate.py <skill_directory>")
        sys.exit(1)

    valid, message = validate_skill(sys.argv[1])
    print(message)
    sys.exit(0 if valid else 1)
