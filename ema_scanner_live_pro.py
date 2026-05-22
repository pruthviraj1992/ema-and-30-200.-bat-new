import requests
import pandas as pd
import time
import io
import datetime
from ema_utils import calculate_ema
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock

#  QUICK CONFIGURATION 
EMA_PERIOD = 30         # Change to 200 for EMA 200
INTERVAL = "5m"         # Options: 1m, 5m, 15m, 30m, 1h, 1d
VOLUME_SMA_PERIOD = 20
VOLUME_SURGE_MULTIPLIER = 3.0
SCAN_DELAY_SECONDS = 30 
# 

# Automatically set appropriate data range based on interval
RANGE_MAP = {
    "1m": "1d",
    "5m": "5d",
    "15m": "5d",
    "30m": "5d",
    "1h": "1mo",
    "1d": "1y"
}
DATA_RANGE = RANGE_MAP.get(INTERVAL, "5d")

# To avoid duplicate alerts
alerted_stocks = set()
alert_lock = Lock()

def get_all_nse_symbols():
    """Fetches all active equity symbols from NSE."""
    print(f"Fetching master list for {INTERVAL} timeframe...")
    url = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
    headers = {'User-Agent': 'Mozilla/5.0'}
    try:
        response = requests.get(url, headers=headers)
        df = pd.read_csv(io.StringIO(response.text))
        df = df[df[' SERIES'] == 'EQ']
        return [f"{sym}.NS" for sym in df['SYMBOL'].tolist()]
    except Exception as e:
        print(f"Error: {e}")
        return []

def check_stock_live(ticker, session):
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval={INTERVAL}&range={DATA_RANGE}"
        response = session.get(url, timeout=5)
        if response.status_code != 200: return None
            
        data = response.json()
        result = data.get('chart', {}).get('result', [])
        if not result: return None
            
        res = result[0]
        timestamps = res.get('timestamp', [])
        indicators = res.get('indicators', {}).get('quote', [{}])[0]
        close_prices = indicators.get('close', [])
        volumes = indicators.get('volume', [])
        
        if not timestamps or len(close_prices) < EMA_PERIOD + 2: return None
            
        df = pd.DataFrame({'Close': close_prices, 'Volume': volumes, 'timestamp': timestamps})
        df['Open'] = indicators.get('open', [])
        df['High'] = indicators.get('high', [])
        df['Low'] = indicators.get('low', [])
        df.dropna(subset=['Close'], inplace=True)
        
        # EMA Calculation
        ema_series = calculate_ema(df['Close'].tolist(), EMA_PERIOD)
df['EMA'] = pd.Series(ema_series, index=df.index)
        df['Vol_SMA'] = df['Volume'].rolling(window=VOLUME_SMA_PERIOD).mean()
        
        # Logic: Current price crossed EMA
        last_idx = len(df) - 1
        prev_idx = len(df) - 2
        
        curr_price = df['Close'].iloc[last_idx]
        curr_ema = df['EMA'].iloc[last_idx]
        prev_price = df['Close'].iloc[prev_idx]
        prev_ema = df['EMA'].iloc[prev_idx]
        
        # Immediate Crossover Detection
        if (prev_price <= prev_ema) and (curr_price > curr_ema):
            # Use max volume of last 2 bars to avoid '0 vol' lag on new bars
            curr_vol = max(df['Volume'].iloc[last_idx], df['Volume'].iloc[prev_idx])
            vol_sma = df['Vol_SMA'].iloc[last_idx]
            vol_mult = curr_vol / vol_sma if vol_sma > 0 else 0
            
            # Convert to IST
            dt = datetime.datetime.fromtimestamp(df['timestamp'].iloc[last_idx]) + datetime.timedelta(hours=5, minutes=30)
            
            return {
                'ticker': ticker, 'price': curr_price, 'ema': curr_ema,
                'time': dt.strftime('%H:%M:%S'), 'vol': curr_vol, 'vol_mult': vol_mult,
                'open': df['Open'].iloc[last_idx], 'high': df['High'].iloc[last_idx], 'low': df['Low'].iloc[last_idx]
            }
        return None
    except: return None

def main():
    print(f"--- LIVE SCANNER: EMA {EMA_PERIOD} | Timeframe: {INTERVAL} ---")
    symbols = get_all_nse_symbols()
    if not symbols: return
        
    session = requests.Session()
    session.headers.update({'User-Agent': 'Mozilla/5.0'})

    while True:
        start_time = time.time()
        print(f"\n[{datetime.datetime.now().strftime('%H:%M:%S')}] Scanning {len(symbols)} stocks...")
        
        new_matches = 0
        with ThreadPoolExecutor(max_workers=100) as executor:
            futures = {executor.submit(check_stock_live, t, session): t for t in symbols}
            for f in as_completed(futures):
                res = f.result()
                if res:
                    ticker = res['ticker']
                    with alert_lock:
                        # Alert key includes minute to prevent spamming the same crossover
                        alert_key = f"{ticker}_{res['time'][:5]}" 
                        if alert_key not in alerted_stocks:
                            alerted_stocks.add(alert_key)
                            print(f"\n[ALERT] {ticker} crossed EMA{EMA_PERIOD}")
                            print(f"   Price: {res['price']:.2f} (EMA: {res['ema']:.2f})")
                            print(f"   Vol: {res['vol']:,} ({res['vol_mult']:.1f}x surge)")
                            print(f"   OHL: {res['open']:.2f} / {res['high']:.2f} / {res['low']:.2f} | Time: {res['time']}")
                            print("-" * 50)
                            new_matches += 1

        print(f"Scan finished in {time.time()-start_time:.1f}s. New matches: {new_matches}")
        if len(alerted_stocks) > 2000: alerted_stocks.clear()
        time.sleep(SCAN_DELAY_SECONDS)

if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: print("\nStopped.")
