import unittest
import pandas as pd
from ema_utils import calculate_ema

class TestEmaAccuracy(unittest.TestCase):
    def test_ema_matches_pandas(self):
        # Generate a deterministic series
        data = [float(i) for i in range(1, 101)]  # 1..100
        period = 20
        # Expected EMA using pandas
        df = pd.DataFrame({'Close': data})
        expected = df['Close'].ewm(span=period, adjust=False).mean().tolist()
        # Our implementation
        result = calculate_ema(data, period)
        # Compare each value with tolerance
        for r, e in zip(result, expected):
            self.assertAlmostEqual(r, e, places=6)

    def test_ema_with_random_data(self):
        import random
        random.seed(0)
        data = [random.random() * 100 for _ in range(200)]
        period = 50
        df = pd.DataFrame({'Close': data})
        expected = df['Close'].ewm(span=period, adjust=False).mean().tolist()
        result = calculate_ema(data, period)
        for r, e in zip(result, expected):
            self.assertAlmostEqual(r, e, places=6)

if __name__ == '__main__':
    unittest.main()
