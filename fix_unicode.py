import os
import re

directory = r'd:\ema200-1min-main'

for filename in os.listdir(directory):
    if filename.endswith('.py'):
        filepath = os.path.join(directory, filename)
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        
        # Remove non-ASCII characters (emojis, etc.)
        new_content = content.encode('ascii', 'ignore').decode('ascii')
        
        if content != new_content:
            with open(filepath, 'w', encoding='ascii') as f:
                f.write(new_content)
            print(f"Fixed Unicode in {filename}")
