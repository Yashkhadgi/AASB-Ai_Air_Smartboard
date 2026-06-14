import pandas as pd
import glob
import os
import json

logs_dir = '/Users/yashkhadgi/AASB/logs/'

csv_files = sorted(glob.glob(os.path.join(logs_dir, 'evaluation_*.csv')))
json_files = sorted(glob.glob(os.path.join(logs_dir, 'summary_*.json')))

results = []
session_num = 1

for csv_file in csv_files:
    filename = os.path.basename(csv_file)
    
    try:
        df = pd.read_csv(csv_file)
        
        avg_fps = round(df['fps'].mean(), 2) if 'fps' in df.columns else 0
        avg_latency = round(df['latency_ms'].mean(), 2) if 'latency_ms' in df.columns else 0
        avg_accuracy = round(df['gesture_accuracy_pct'].mean(), 2) if 'gesture_accuracy_pct' in df.columns else 0
        avg_sqi = round(df['sqi'].mean(), 4) if 'sqi' in df.columns else 0
        frames = len(df)
        
        # Get stroke count from matching summary JSON
        json_match = csv_file.replace('evaluation_', 'summary_').replace('.csv', '.json')
        strokes = 0
        if os.path.exists(json_match):
            with open(json_match) as f:
                summary = json.load(f)
                strokes = summary.get('total_strokes', 0)
        
        # Duration
        if 'timestamp' in df.columns:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            duration = round((df['timestamp'].iloc[-1] - df['timestamp'].iloc[0]).total_seconds(), 1)
        else:
            duration = 0
        
        results.append({
            'Session': f'S{session_num}',
            'CSV File': filename,
            'Frames': frames,
            'Duration (s)': duration,
            'Avg FPS': avg_fps,
            'Avg Latency (ms)': avg_latency,
            'Gesture Accuracy (%)': avg_accuracy,
            'Avg SQI': avg_sqi,
            'Strokes': strokes,
        })
        session_num += 1
        
    except Exception as e:
        print(f"Error: {filename} — {e}")

df_result = pd.DataFrame(results)

# Sort by accuracy descending
df_sorted = df_result.sort_values('Gesture Accuracy (%)', ascending=False).reset_index(drop=True)

print("\n=== ALL SESSIONS (sorted by accuracy) ===\n")
print(df_sorted.to_markdown(index=False))

print(f"\nTotal Sessions: {len(results)}")
print(f"Total Frames: {df_result['Frames'].sum():,}")
print(f"Total Strokes: {df_result['Strokes'].sum():,}")
print(f"\nMean FPS: {df_result['Avg FPS'].mean():.2f}")
print(f"Mean Latency: {df_result['Avg Latency (ms)'].mean():.2f} ms")
print(f"Mean Accuracy: {df_result['Gesture Accuracy (%)'].mean():.2f}%")
print(f"Mean SQI: {df_result['Avg SQI'].mean():.4f}")

# Also save as CSV
df_sorted.to_csv('/Users/yashkhadgi/AASB/logs/session_summary_table.csv', index=False)
print("\nSaved to logs/session_summary_table.csv")
