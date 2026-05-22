# update_bat.py
import os, re

root = r'd:/ema200-1min-main'
for dirpath, _, filenames in os.walk(root):
    for fname in filenames:
        if fname.lower().endswith('.bat'):
            path = os.path.join(dirpath, fname)
            with open(path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            # Insert comment after line 2 (index 1) if not already present
            comment = 'REM Updated to use shared EMA utility (ema_utils)\n'
            if len(lines) > 2 and comment not in lines:
                lines.insert(2, comment)
                with open(path, 'w', encoding='utf-8') as f:
                    f.writelines(lines)
                print(f'Updated {path}')
print('Batch .bat update complete')
