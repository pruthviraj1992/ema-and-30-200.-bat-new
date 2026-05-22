import os

directory = r'd:\ema200-1min-main'

for filename in os.listdir(directory):
    if filename.endswith('.py') and ('ema30' in filename or 'ema200' in filename) and 'fix' not in filename and 'bulk' not in filename:
        # Create a matching .bat filename
        base_name = os.path.splitext(filename)[0]
        bat_filename = f"Run_{base_name}.bat"
        bat_filepath = os.path.join(directory, bat_filename)
        
        # Batch file content
        bat_content = f"""@echo off
echo Starting {base_name} Scanner...
echo Running with Python 3.13 for stability.
py -3.13 "{os.path.join(directory, filename)}"
pause
"""
        
        with open(bat_filepath, 'w') as f:
            f.write(bat_content)
        print(f"Created launcher for {filename}")
