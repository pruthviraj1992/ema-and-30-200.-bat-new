import os
from ema_utils import calculate_ema

directory = r'd:\ema200-1min-main'

# Master Template for Live Speed Scanner with WHATSAPP and LOGGING
TEMPLATE = r"""import requests
import pandas as pd
import time
import io
import datetime
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock

# ─── CONFIGURATION (Auto-Generated) ───
EMA_PERIOD = __EMA_PERIOD__
INTERVAL = "__INTERVAL__"
VOLUME_SURGE_MULTIPLIER = 3.0
VOLUME_SMA_PERIOD = 20
SCAN_DELAY_SECONDS = 30
LOG_FILE = f"ema{EMA_PERIOD}_{INTERVAL}_live_alerts.txt"

# --- WHATSAPP SETTINGS ---
WHATSAPP_PHONE = "+918885659569"
WHATSAPP_API_KEY = "ADD_YOUR_API_KEY"
ENABLE_WHATSAPP = True
# ──────────────────────────────────────

RANGE_MAP = {
    "1m": "1d", "5m": "5d", "15m": "5d", "30m": "5d", "1h": "1mo", "1d": "1y"
}
DATA_RANGE = RANGE_MAP.get(INTERVAL, "5d")

alerted_stocks = set()
alert_lock = Lock()

def send_whatsapp(message):
    if not ENABLE_WHATSAPP or WHATSAPP_API_KEY == "ADD_YOUR_API_KEY":
        return
    try:
        encoded_msg = urllib.parse.quote(message)
        url = f"https://api.callmebot.com/whatsapp.php?phone={WHATSAPP_PHONE}&text={encoded_msg}&apikey={WHATSAPP_API_KEY}"
        requests.get(url, timeout=10)
    except:
        pass

def log_to_file(message):
    with open(LOG_FILE, "a", encoding='utf-8') as f:
        f.write(message + "\n")

def get_all_nse_symbols():
    url = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
    headers = {'User-Agent': 'Mozilla/5.0'}
    try:
        response = requests.get(url, headers=headers)
        df = pd.read_csv(io.StringIO(response.text))
        df = df[df[' SERIES'] == 'EQ']
        return [f"{sym}.NS" for sym in df['SYMBOL'].tolist()]
    except: return []

def check_stock_live(ticker, session):
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval={INTERVAL}&range={DATA_RANGE}"
        response = session.get(url, timeout=5)
        if response.status_code != 200: return None
        data = response.json()
        res = data.get('chart', {}).get('result', [])[0]
        indicators = res.get('indicators', {}).get('quote', [{}])[0]
        close_prices = indicators.get('close', [])
        if len(close_prices) < EMA_PERIOD + 2: return None
        
        df = pd.DataFrame({
            'Close': close_prices, 
            'Volume': indicators.get('volume', []),
            'Open': indicators.get('open', []),
            'High': indicators.get('high', []),
            'Low': indicators.get('low', []),
            'timestamp': res.get('timestamp', [])
        })
        df.dropna(subset=['Close'], inplace=True)
        ema_series = calculate_ema(df['Close'].tolist(), EMA_PERIOD)
df['EMA'] = pd.Series(ema_series, index=df.index)
        df['Vol_SMA'] = df['Volume'].rolling(window=VOLUME_SMA_PERIOD).mean()
        
        last = len(df) - 1
        prev = len(df) - 2
        
        if (df['Close'].iloc[prev] <= df['EMA'].iloc[prev]) and (df['Close'].iloc[last] > df['EMA'].iloc[last]):
            vol = max(df['Volume'].iloc[last], df['Volume'].iloc[prev])
            v_sma = df['Vol_SMA'].iloc[last]
            dt = datetime.datetime.fromtimestamp(df['timestamp'].iloc[last]) + datetime.timedelta(hours=5, minutes=30)
            return {
                'ticker': ticker, 'price': df['Close'].iloc[last], 'ema': df['EMA'].iloc[last],
                'time': dt.strftime('%H:%M:%S'), 'vol': vol, 'vol_mult': vol/v_sma if v_sma > 0 else 0,
                'o': df['Open'].iloc[last], 'h': df['High'].iloc[last], 'l': df['Low'].iloc[last]
            }
        return None
    except: return None

def main():
    print(f"--- LIVE SCANNER: EMA {EMA_PERIOD} | Interval: {INTERVAL} ---")
    if ENABLE_WHATSAPP:
        print(f"--- WhatsApp Alerts: ENABLED for {WHATSAPP_PHONE} ---")
    else:
        print("--- WhatsApp Alerts: DISABLED (Fill in details at top of file) ---")

    symbols = get_all_nse_symbols()
    if not symbols: return
    session = requests.Session()
    session.headers.update({'User-Agent': 'Mozilla/5.0'})

    while True:
        print(f"\n[{datetime.datetime.now().strftime('%H:%M:%S')}] Scanning...")
        with ThreadPoolExecutor(max_workers=100) as executor:
            futures = {executor.submit(check_stock_live, t, session): t for t in symbols}
            for f in as_completed(futures):
                res = f.result()
                if res:
                    ticker = res['ticker']
                    with alert_lock:
                        key = f"{ticker}_{res['time'][:5]}"
                        if key not in alerted_stocks:
                            alerted_stocks.add(key)
                            alert_text = f"\n[ALERT] {ticker} crossed EMA{EMA_PERIOD}\n"
                            alert_text += f"   Price: {res['price']:.2f} (EMA: {res['ema']:.2f})\n"
                            alert_text += f"   Vol: {res['vol']:,} ({res['vol_mult']:.1f}x) | Time: {res['time']}\n"
                            alert_text += f"   OHL: {res['o']:.2f} / {res['h']:.2f} / {res['l']:.2f}\n"
                            alert_text += "-" * 50
                            
                            print(alert_text)
                            log_to_file(alert_text)
                            
                            # Send WhatsApp
                            wa_msg = f"CROSSOVER: {ticker}\nPrice: {res['price']:.2f}\nVol: {res['vol_mult']:.1f}x\nTime: {res['time']}"
                            send_whatsapp(wa_msg)
                            
        if len(alerted_stocks) > 5000: alerted_stocks.clear()
        time.sleep(SCAN_DELAY_SECONDS)

if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: pass
"""

for filename in os.listdir(directory):
    if filename.endswith('.py') and ('ema30' in filename or 'ema200' in filename) and 'fix' not in filename and 'bulk' not in filename:
        ema = "200" if "ema200" in filename else "30"
        
        # Determine Interval
        interval = "5m" # default
        if '1min' in filename: interval = "1m"
        elif '15min' in filename: interval = "15m"
        elif '30min' in filename: interval = "30m"
        elif '5min' in filename: interval = "5m"
        elif '1hour' in filename: interval = "1h"
        elif 'daily' in filename: interval = "1d"
        
        new_code = TEMPLATE.replace("__EMA_PERIOD__", ema).replace("__INTERVAL__", interval)
        
        filepath = os.path.join(directory, filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(new_code)
        print(f"Updated {filename} with WhatsApp support (EMA {ema}, {interval})")
