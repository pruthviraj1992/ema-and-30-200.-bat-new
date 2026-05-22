import requests
import pandas as pd
import time
import io
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed

def get_all_nse_symbols():
    """Fetches all active equity symbols from NSE."""
    print("Fetching the master list of all NSE stocks...")
    url = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
    headers = {'User-Agent': 'Mozilla/5.0'}
    
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        df = pd.read_csv(io.StringIO(response.text))
        # Keep only EQ series (regular equities)
        df = df[df[' SERIES'] == 'EQ']
        symbols = df['SYMBOL'].tolist()
        # Add .NS suffix for Yahoo Finance
        yf_symbols = [f"{sym}.NS" for sym in symbols]
        print(f"Found {len(yf_symbols)} stocks to scan.")
        return yf_symbols
    except Exception as e:
        print(f"Error fetching NSE symbols: {e}")
        return []

def check_ema(ticker, interval, period, data_range, volume_surge=False, surge_mult=3.0, session=None):
    """Checks if a single ticker is trading above its EMA with optional volume surge."""
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval={interval}&range={data_range}"
        if session:
            response = session.get(url, timeout=10)
        else:
            headers = {'User-Agent': 'Mozilla/5.0'}
            response = requests.get(url, headers=headers, timeout=10)
        
        if response.status_code != 200:
            return ticker, False, None, None, None, None, None
            
        data = response.json()
        result = data.get('chart', {}).get('result', [])
        
        if not result:
            return ticker, False, None, None, None, None, None
            
        timestamps = result[0].get('timestamp', [])
        quote = result[0].get('indicators', {}).get('quote', [{}])[0]
        close_prices = quote.get('close', [])
        volumes = quote.get('volume', [])
        
        if not timestamps or not close_prices or (volume_surge and not volumes):
            return ticker, False, None, None, None, None, None
            
        df = pd.DataFrame({'timestamp': timestamps, 'Close': close_prices, 'Volume': volumes})
        df.dropna(subset=['Close'], inplace=True)
        if volume_surge:
            df.dropna(subset=['Volume'], inplace=True)
        
        if len(df) < period:
            return ticker, False, None, None, None, None, None
            
        # Calculate the Exponential Moving Average
        ema_col = f'EMA_{period}'
        df[ema_col] = df['Close'].ewm(span=period, adjust=False).mean()
        
        # Calculate Volume Surge if requested
        is_surge_match = True
        current_vol = 0
        current_mult = 0.0
        if volume_surge:
            df['Volume_SMA'] = df['Volume'].rolling(window=20).mean()
            df['Volume_Surge'] = df['Volume'] > (surge_mult * df['Volume_SMA'])
            # We'll check this later during the crossover filter
        
        # Convert timestamp to IST datetime to filter for today
        df['datetime'] = pd.to_datetime(df['timestamp'], unit='s', utc=True).dt.tz_convert('Asia/Kolkata')
        today = pd.Timestamp.now(tz='Asia/Kolkata').date()
        
        # Identify crossovers (previous price <= previous EMA, current price > current EMA)
        df['is_above'] = df['Close'] > df[ema_col]
        df['crossover_up'] = (df['is_above'] == True) & (df['is_above'].shift(1) == False)
        
        # Filter for today's crossovers
        if volume_surge:
            crossover_today = df[(df['datetime'].dt.date == today) & (df['crossover_up'] == True) & (df['Volume_Surge'] == True)]
        else:
            crossover_today = df[(df['datetime'].dt.date == today) & (df['crossover_up'] == True)]
            
        passed_above_today = not crossover_today.empty
        
        recent_crossover_time = None
        if passed_above_today:
            match = crossover_today.iloc[-1]
            if interval in ['1d', '1wk', '1mo']:
                recent_crossover_time = match['datetime'].strftime('%Y-%m-%d')
            else:
                recent_crossover_time = match['datetime'].strftime('%H:%M:%S')
            
            if volume_surge:
                current_vol = int(match['Volume'])
                current_mult = match['Volume'] / match['Volume_SMA'] if match['Volume_SMA'] > 0 else 0.0
        
        latest_price = df['Close'].iloc[-1]
        latest_ema = df[ema_col].iloc[-1]
        
        is_above = passed_above_today and (latest_price > latest_ema)
        
        return ticker, is_above, latest_price, latest_ema, recent_crossover_time, current_vol, current_mult
        
    except Exception:
        return ticker, False, None, None, None, None, None

def main():
    parser = argparse.ArgumentParser(description='Flexible EMA Crossover Scanner with Volume Surge Option')
    parser.add_argument('--period', type=int, default=30, help='EMA period (default: 30)')
    parser.add_argument('--interval', type=str, default='5m', help='Timeframe interval (1m, 5m, 15m, 1h, 1d, etc.)')
    parser.add_argument('--range', type=str, default='60d', help='Data range (5d, 60d, 1y, etc.)')
    parser.add_argument('--volume', action='store_true', help='Enable volume surge detection at crossover')
    parser.add_argument('--multiplier', type=float, default=3.0, help='Volume surge multiplier (default: 3.0)')
    parser.add_argument('--workers', type=int, default=200, help='Number of thread workers (default: 200)')
    
    args = parser.parse_args()
    
    print(f"--- {args.period} EMA {args.interval} Timeframe Scanner ---")
    print(f"Config: Period={args.period}, Interval={args.interval}, Range={args.range}, VolumeSurge={args.volume} ({args.multiplier}x)")
    
    stocks = get_all_nse_symbols()
    if not stocks:
        print("Failed to get stock list. Exiting.")
        return
        
    print(f"\nStarting scan of {len(stocks)} stocks...")
    
    matches = []
    completed = 0
    total = len(stocks)
    
    session = requests.Session()
    session.headers.update({'User-Agent': 'Mozilla/5.0'})
    
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        future_to_ticker = {executor.submit(check_ema, ticker, args.interval, args.period, args.range, args.volume, args.multiplier, session): ticker for ticker in stocks}
        
        for future in as_completed(future_to_ticker):
            ticker, is_above, price, ema, crossover_time, vol, mult = future.result()
            completed += 1
            
            if is_above:
                matches.append((ticker, price, ema, crossover_time, vol, mult))
                
            if completed % 100 == 0:
                print(f"Progress: {completed}/{total} stocks checked... Found {len(matches)} matches so far.")

    print("\n--- Scan Complete ---")
    print(f"Total stocks checked: {total}")
    print(f"Total matches: {len(matches)}")
    
    if matches:
        output_file = f"ema{args.period}_{args.interval}_results.txt"
        with open(output_file, "w") as f:
            header = f"Stocks that PASSED ABOVE {args.period} EMA today on {args.interval} timeframe"
            if args.volume:
                header += f" WITH Volume Surge (>{args.multiplier}x)"
            f.write(header + ":\n")
            
            if args.volume:
                f.write(f"{'Symbol':<15} | {'Current Price':>13} | {f'{args.period} EMA':>10} | {'Crossover Info':>14} | {'Surge Vol':>10} | {'Surge Mult':>10}\n")
                f.write("-" * 88 + "\n")
            else:
                f.write(f"{'Symbol':<15} | {'Current Price':>13} | {f'{args.period} EMA':>10} | {'Crossover Info':>14}\n")
                f.write("-" * 61 + "\n")
                
            sorted_matches = sorted(matches, key=lambda x: x[3] if x[3] else "0", reverse=True)
            for m in sorted_matches:
                if args.volume:
                    line = f"{m[0]:<15} | {m[1]:>13.2f} | {m[2]:>10.2f} | {m[3]:>14} | {m[4]:>10} | {m[5]:>9.1f}x\n"
                else:
                    line = f"{m[0]:<15} | {m[1]:>13.2f} | {m[2]:>10.2f} | {m[3]:>14}\n"
                f.write(line)
                
        print(f"\nThe full list of matching stocks has been saved to: {output_file}")
        
        print("\nTop 30 matches:")
        for m in sorted_matches[:30]:
            info = f"- {m[0]:<15}: Price {m[1]:>8.2f} (EMA: {m[2]:>8.2f}) [Crossed: {m[3]}]"
            if args.volume:
                info += f" [Vol: {m[4]}, Mult: {m[5]:.1f}x]"
            print(info)
    else:
        print(f"No matches found for the given criteria.")

if __name__ == "__main__":
    main()
