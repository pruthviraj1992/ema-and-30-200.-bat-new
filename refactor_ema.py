# refactor_ema.py
import os, re, sys

def replace_in_file(path):
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    # Add import if not present
    if "from ema_utils import calculate_ema" not in content:
        # Insert after other imports (after first block of imports)
        imports_end = re.search(r"^(import .+\n)+", content, re.MULTILINE)
        if imports_end:
            insert_pos = imports_end.end()
            content = content[:insert_pos] + "from ema_utils import calculate_ema\n" + content[insert_pos:]
        else:
            content = "from ema_utils import calculate_ema\n" + content
    # Replace EMA calculation line
    pattern = r"df\['EMA'\] = df\['Close'\]\.ewm\(span=EMA_PERIOD, adjust=False\)\.mean\(\)"
    replacement = "ema_series = calculate_ema(df['Close'].tolist(), EMA_PERIOD)\ndf['EMA'] = pd.Series(ema_series, index=df.index)"
    new_content, count = re.subn(pattern, replacement, content)
    if count:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(new_content)
        print(f"Updated {path}")

root = r'd:/ema200-1min-main'
for dirpath, _, filenames in os.walk(root):
    for fname in filenames:
        if fname.endswith('.py') and fname != 'ema_utils.py':
            replace_in_file(os.path.join(dirpath, fname))
print('Refactor complete')
