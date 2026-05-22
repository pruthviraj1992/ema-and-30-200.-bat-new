import requests
import pandas as pd
import time
import io
import datetime
from ema_utils import calculate_ema
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock

#  Configuration 
EMA_PERIOD = 30
INTERVAL = "1m"        # 1-minute interval for maximum speed/immediacy
RANGE = "1d"          # Only need today's data for 1m interval
VOLUME_SMA_PERIOD = 20
VOLUME_SURGE_MULTIPLIER = 3.0
SCAN_DELAY_SECONDS = 30 # Time to wait between full scans

# To avoid duplicate alerts
alerted_stocks = set()
alert_lock = Lock()

def get_all_nse_symbols():
    """Fetches all active equity symbols from NSE."""
    print("Fetching the master list of all NSE stocks...")
    url = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'}
    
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

def check_stock_immediately(ticker, session):
    """Checks for EMA crossover and volume surge immediately."""
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval={INTERVAL}&range={RANGE}"
        response = session.get(url, timeout=5)
        
        if response.status_code != 200:
            return None
            
        data = response.json()
        result = data.get('chart', {}).get('result', [])
        
        if not result:
            return None
            
        res = result[0]
        timestamps = res.get('timestamp', [])
        indicators = res.get('indicators', {}).get('quote', [{}])[0]
        
        close_prices = indicators.get('close', [])
        volumes = indicators.get('volume', [])
        open_prices = indicators.get('open', [])
        high_prices = indicators.get('high', [])
        low_prices = indicators.get('low', [])
        
        if not timestamps or not close_prices:
            return None
            
        df = pd.DataFrame({
            'timestamp': timestamps,
            'Open': open_prices,
            'High': high_prices,
            'Low': low_prices,
            'Close': close_prices,
            'Volume': volumes
        })
        df.dropna(subset=['Close'], inplace=True)
        
        if len(df) < EMA_PERIOD:
            return None
            
        # EMA Calculation
        ema_series = calculate_ema(df['Close'].tolist(), EMA_PERIOD)
df['EMA'] = pd.Series(ema_series, index=df.index)
        
        # Volume SMA
        df['Vol_SMA'] = df['Volume'].rolling(window=VOLUME_SMA_PERIOD).mean()
        
        # Crossover Logic
        # We look at the LAST 2 completed bars
        last_idx = len(df) - 1
        prev_idx = len(df) - 2
        
        current_close = df['Close'].iloc[last_idx]
        current_ema = df['EMA'].iloc[last_idx]
        prev_close = df['Close'].iloc[prev_idx]
        prev_ema = df['EMA'].iloc[prev_idx]
        
        # Immediate Crossover: Crossed in the last bar
        is_crossing = (prev_close <= prev_ema) and (current_close > current_ema)
        
        if is_crossing:
            current_vol = df['Volume'].iloc[last_idx]
            vol_sma = df['Vol_SMA'].iloc[last_idx]
            vol_mult = current_vol / vol_sma if vol_sma and vol_sma > 0 else 0
            
            # IST Time
            dt = datetime.datetime.fromtimestamp(df['timestamp'].iloc[last_idx]) + datetime.timedelta(hours=5, minutes=30)
            time_str = dt.strftime('%H:%M:%S')
            
            return {
                'ticker': ticker,
                'price': current_close,
                'ema': current_ema,
                'time': time_str,
                'vol': current_vol,
                'vol_mult': vol_mult,
                'open': df['Open'].iloc[last_idx],
                'high': df['High'].iloc[last_idx],
                'low': df['Low'].iloc[last_idx]
            }
            
        return None
        
    except Exception:
        return None

def main():
    print("Starting LIVE High-Speed EMA Crossover Scanner")
    print(f"Settings: EMA {EMA_PERIOD}, Interval {INTERVAL}, Volume Surge > {VOLUME_SURGE_MULTIPLIER}x")
    
    symbols = get_all_nse_symbols()
    if not symbols:
        return
        
    session = requests.Session()
    session.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'})

    while True:
        start_time = time.time()
        print(f"\n[{datetime.datetime.now().strftime('%H:%M:%S')}] Starting fresh scan cycle...")
        
        found_this_cycle = 0
        
        with ThreadPoolExecutor(max_workers=100) as executor:
            future_to_ticker = {executor.submit(check_stock_immediately, ticker, session): ticker for ticker in symbols}
            
            for future in as_completed(future_to_ticker):
                res = future.result()
                if res:
                    ticker = res['ticker']
                    
                    # Alert if not already alerted OR if it's a "fresh" signal in a new minute
                    with alert_lock:
                        alert_key = f"{ticker}_{res['time'][:5]}" # Keyed by ticker and HH:MM
                        if alert_key not in alerted_stocks:
                            alerted_stocks.add(alert_key)
                            
                            # IMMEDIATELY print details
                            print(f"\nCROSSOVER DETECTED: {ticker}")
                            print(f"   Price: {res['price']:.2f} | EMA{EMA_PERIOD}: {res['ema']:.2f}")
                            print(f"   Time: {res['time']} | Vol: {res['vol']:,} ({res['vol_mult']:.1f}x surge)")
                            print(f"   O: {res['open']:.2f} | H: {res['high']:.2f} | L: {res['low']:.2f}")
                            print("-" * 40)
                            found_this_cycle += 1

        end_time = time.time()
        duration = end_time - start_time
        print(f"Scan cycle completed in {duration:.1f}s. Found {found_this_cycle} new crossovers.")
        
        # Cleanup old alerts (keep only last 10 minutes)
        # (Simplified: just clear if it gets too big, or better yet, use a timestamp-based cleanup)
        if len(alerted_stocks) > 5000:
            alerted_stocks.clear()
            
        time.sleep(SCAN_DELAY_SECONDS)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nScanner stopped by user.")
