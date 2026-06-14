import pandas as pd
import matplotlib.pyplot as plt
import numpy as np

# Load real CSV
df = pd.read_csv('/Users/yashkhadgi/AASB/logs/evaluation_20260609_105917.csv')
df['timestamp'] = pd.to_datetime(df['timestamp'])
df = df.head(200)  # first 200 frames

fig, axes = plt.subplots(2, 1, figsize=(12, 6))
fig.suptitle('AASB Real-Time Metrics — Session 1 (First 200 Frames)')

# FPS over time
axes[0].plot(range(len(df)), df['fps'], color='#00C896', linewidth=0.8, alpha=0.7)
axes[0].axhline(y=df['fps'].mean(), color='red', linestyle='--',
                label=f"Mean: {df['fps'].mean():.1f} FPS")
axes[0].set_ylabel('FPS')
axes[0].set_title('Frame Rate Over Time')
axes[0].legend()
axes[0].grid(True, alpha=0.3)

# Latency over time
axes[1].plot(range(len(df)), df['latency_ms'], color='#4A9EFF', linewidth=0.8, alpha=0.7)
axes[1].axhline(y=df['latency_ms'].mean(), color='red', linestyle='--',
                label=f"Mean: {df['latency_ms'].mean():.1f} ms")
axes[1].set_ylabel('Latency (ms)')
axes[1].set_title('End-to-End Latency Over Time')
axes[1].set_xlabel('Frame Number')
axes[1].legend()
axes[1].grid(True, alpha=0.3)

plt.tight_layout()
plt.savefig('realtime_metrics.png', dpi=300, bbox_inches='tight')
plt.show()
print("Saved: realtime_metrics.png")