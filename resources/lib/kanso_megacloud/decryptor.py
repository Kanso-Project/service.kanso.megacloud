# -*- coding: utf-8 -*-
"""Pure-Python MegaCloud / Rabbitstream 3-layer cipher reversal engine.

Zero external or Kodi dependencies. Supports both IEEE 754 float64 keygen
(matching upstream V8/Node.js ``Number(BigInt)`` precision) and exact integer
fallback.
"""
import base64
import math

# Upstream crypto constants (kept synchronized by tools/transform.py)
KEYGEN_HASH_MULT_VAL = 31
KEYGEN_XOR_VAL = 247
KEYGEN_SHIFT_VAL = 5
LCG_MULT = 1103515245
LCG_ADD = 12345


class MegacloudDecryptor:
    """Standalone pure-Python MegaCloud / Rabbitstream cipher reversal engine."""

    def __init__(self):
        self.char_array = [chr(32 + i) for i in range(95)]  # ASCII 32-126 (95 chars)

    def keygen2(self, megacloud_key: str, client_key: str, use_float_hash: bool = True) -> str:
        """Derive decryption key from secret and nonce."""
        temp_key = megacloud_key + client_key
        if not temp_key:
            return ''

        hash_val = 0
        keygen_hash_mult_val = KEYGEN_HASH_MULT_VAL
        for char in temp_key:
            hash_val = ord(char) + hash_val * keygen_hash_mult_val + (hash_val << 7) - hash_val

        hash_val = abs(hash_val)
        if use_float_hash:
            # Replicates JavaScript IEEE 754 float64 conversion:
            # Number(hashVal % 0x7FFFFFFFFFFFFFFFn)
            l_hash = int(float(hash_val % 0x7FFFFFFFFFFFFFFF))
        else:
            l_hash = hash_val % 0x7FFFFFFFFFFFFFFF

        temp_key = ''.join(chr(ord(c) ^ KEYGEN_XOR_VAL) for c in temp_key)

        pivot = (l_hash % len(temp_key)) + KEYGEN_SHIFT_VAL
        temp_key = temp_key[pivot:] + temp_key[:pivot]

        leaf_str = client_key[::-1]
        max_len = max(len(temp_key), len(leaf_str))
        parts = []
        for i in range(max_len):
            if i < len(temp_key):
                parts.append(temp_key[i])
            if i < len(leaf_str):
                parts.append(leaf_str[i])

        return_key = ''.join(parts)[:96 + l_hash % 33]
        return ''.join(chr((ord(c) % 95) + 32) for c in return_key)

    def columnar_cipher2(self, src: str, ikey: str) -> str:
        """Reverse columnar transposition cipher."""
        if not src or not ikey:
            return src
        column_count = len(ikey)
        row_count = math.ceil(len(src) / column_count)

        grid = [[' ' for _ in range(column_count)] for _ in range(row_count)]
        key_map = [{'char': char, 'idx': index} for index, char in enumerate(ikey)]
        sorted_map = sorted(key_map, key=lambda x: ord(x['char']))

        src_index = 0
        for item in sorted_map:
            idx = item['idx']
            for r in range(row_count):
                if src_index < len(src):
                    grid[r][idx] = src[src_index]
                    src_index += 1

        res = []
        for r in range(row_count):
            for c in range(column_count):
                res.append(grid[r][c])
        return ''.join(res)

    def seed_shuffle2(self, char_array, ikey: str):
        """Deterministic Fisher-Yates unshuffle using LCG PRNG."""
        hash_val = 0
        for char in ikey:
            hash_val = (hash_val * 31 + ord(char)) & 0xFFFFFFFF

        shuffle_num = hash_val

        def pseudo_rand(arg):
            nonlocal shuffle_num
            shuffle_num = (shuffle_num * LCG_MULT + LCG_ADD) & 0x7FFFFFFF
            return shuffle_num % arg

        ret_list = list(char_array)
        for i in range(len(ret_list) - 1, 0, -1):
            swap_index = pseudo_rand(i + 1)
            ret_list[i], ret_list[swap_index] = ret_list[swap_index], ret_list[i]
        return ret_list

    def decrypt(self, encrypted_src: str, nonce: str, secret: str) -> str:
        """Decrypt MegaCloud 3-layer encrypted ciphertext.

        Tries IEEE 754 float64 keygen first (matching upstream V8/Node.js),
        then exact integer keygen fallback.
        """
        if not encrypted_src or not nonce or not secret:
            return ''

        last_dec = ''
        for use_float in (True, False):
            try:
                dec = self._decrypt_internal(encrypted_src, nonce, secret, use_float=use_float)
                if dec:
                    if dec.startswith('[') or dec.startswith('{'):
                        return dec
                    if not last_dec:
                        last_dec = dec
            except Exception:
                continue
        return last_dec

    def _decrypt_internal(
        self,
        encrypted_src: str,
        nonce: str,
        secret: str,
        use_float: bool = True,
    ) -> str:
        layers = 3
        gen_key = self.keygen2(secret, nonce, use_float_hash=use_float)
        if not gen_key:
            return ''
        dec_src = base64.b64decode(encrypted_src).decode('latin1')

        char_index = {ch: idx for idx, ch in enumerate(self.char_array)}

        for iteration in range(layers, 0, -1):
            layer_key = gen_key + str(iteration)

            hash_val = 0
            for char in layer_key:
                hash_val = (hash_val * 31 + ord(char)) & 0xFFFFFFFF

            seed = hash_val

            def seed_rand(arg):
                nonlocal seed
                seed = (seed * LCG_MULT + LCG_ADD) & 0x7FFFFFFF
                return seed % arg

            shifted_chars = []
            for char in dec_src:
                c_idx = char_index.get(char)
                if c_idx is not None:
                    rand_num = seed_rand(95)
                    new_idx = (c_idx - rand_num + 95) % 95
                    shifted_chars.append(self.char_array[new_idx])
                else:
                    shifted_chars.append(char)
            dec_src = ''.join(shifted_chars)

            dec_src = self.columnar_cipher2(dec_src, layer_key)

            sub_values = self.seed_shuffle2(self.char_array, layer_key)
            char_map = {char: self.char_array[idx] for idx, char in enumerate(sub_values)}

            dec_src = ''.join(char_map.get(char, char) for char in dec_src)

        try:
            data_len = int(dec_src[:4])
            if data_len >= 0:
                return dec_src[4:4 + data_len]
        except (ValueError, IndexError):
            pass
        return dec_src
