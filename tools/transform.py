# -*- coding: utf-8 -*-
"""Synchronize upstream mega-embed-2 cipher constants into kanso_megacloud/decryptor.py."""
import os
import re
import sys


def get_js_content(repo_path: str) -> str:
    api_path = os.path.join(repo_path, 'api', 'mega.js')
    if not os.path.exists(api_path):
        raise FileNotFoundError(f"Could not find mega.js at {api_path}")
    with open(api_path, 'r', encoding='utf-8') as f:
        return f.read()


def get_py_content(file_path: str) -> str:
    with open(file_path, 'r', encoding='utf-8') as f:
        return f.read()


def extract_and_patch(js_content: str, py_content: str):
    changes_made = False

    # 1. keygenHashMultVal -> KEYGEN_HASH_MULT_VAL
    mult_match = re.search(r'var keygenHashMultVal = (\d+)n', js_content)
    if mult_match:
        mult_val = mult_match.group(1)
        new_py, count = re.subn(
            r'KEYGEN_HASH_MULT_VAL = \d+',
            f'KEYGEN_HASH_MULT_VAL = {mult_val}',
            py_content,
        )
        if count > 0 and new_py != py_content:
            py_content = new_py
            changes_made = True
            print(f"Updated KEYGEN_HASH_MULT_VAL to {mult_val}")

    # 2. keygenXORVal -> KEYGEN_XOR_VAL
    xor_match = re.search(r'var keygenXORVal = (\d+);', js_content)
    if xor_match:
        xor_val = xor_match.group(1)
        new_py, count = re.subn(
            r'KEYGEN_XOR_VAL = \d+',
            f'KEYGEN_XOR_VAL = {xor_val}',
            py_content,
        )
        if count > 0 and new_py != py_content:
            py_content = new_py
            changes_made = True
            print(f"Updated KEYGEN_XOR_VAL to {xor_val}")

    # 3. keygenShiftVal -> KEYGEN_SHIFT_VAL
    shift_match = re.search(r'var keygenShiftVal = (\d+)', js_content)
    if shift_match:
        shift_val = shift_match.group(1)
        new_py, count = re.subn(
            r'KEYGEN_SHIFT_VAL = \d+',
            f'KEYGEN_SHIFT_VAL = {shift_val}',
            py_content,
        )
        if count > 0 and new_py != py_content:
            py_content = new_py
            changes_made = True
            print(f"Updated KEYGEN_SHIFT_VAL to {shift_val}")

    # 4. PRNG constants -> LCG_MULT & LCG_ADD
    lcg_match = re.search(r'shuffleNum \* (\d+)n \+ (\d+)n', js_content)
    if lcg_match:
        lcg_mult, lcg_add = lcg_match.group(1), lcg_match.group(2)
        new_py, c1 = re.subn(r'LCG_MULT = \d+', f'LCG_MULT = {lcg_mult}', py_content)
        new_py, c2 = re.subn(r'LCG_ADD = \d+', f'LCG_ADD = {lcg_add}', new_py)
        if (c1 > 0 or c2 > 0) and new_py != py_content:
            py_content = new_py
            changes_made = True
            print(f"Updated PRNG constants to {lcg_mult} and {lcg_add}")

    return py_content, changes_made


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python transform.py <path_to_mega_embed_2_repo> <path_to_megacloud_addon>")
        sys.exit(1)

    repo_path = sys.argv[1]
    addon_path = sys.argv[2]

    js_content = get_js_content(repo_path)
    py_file = os.path.join(addon_path, 'resources', 'lib', 'kanso_megacloud', 'decryptor.py')
    py_content = get_py_content(py_file)

    new_py_content, changed = extract_and_patch(js_content, py_content)

    if changed:
        with open(py_file, 'w', encoding='utf-8') as f:
            f.write(new_py_content)
        print("Successfully updated kanso_megacloud/decryptor.py with upstream values.")
        sys.exit(0)  # Changes made
    else:
        print("No changes needed. Python logic is up-to-date with upstream JavaScript.")
        sys.exit(2)  # No changes
