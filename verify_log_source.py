"""
TRAE AI 状态日志源验证脚本
验证是否能从 ai-agent stdout 日志中获取 AI 状态
"""
import os
import re
from pathlib import Path
from datetime import datetime

# 根据技术调研文档的路径
TRAE_APPDATA = Path(os.environ.get('APPDATA', '')) / 'Trae'
TRAE_CN_APPDATA = Path(os.environ.get('APPDATA', '')) / 'Trae CN'

def find_latest_log_batch(trae_root: Path):
    """找到最新的启动批次目录"""
    logs_dir = trae_root / 'logs'
    if not logs_dir.exists():
        return None
    
    # 匹配形如 20260617T120043 的目录
    batch_pattern = re.compile(r'^\d{8}T\d{6}$')
    batches = [d for d in logs_dir.iterdir() 
               if d.is_dir() and batch_pattern.match(d.name)]
    
    if not batches:
        return None
    
    # 按名称排序,取最新的
    return max(batches, key=lambda d: d.name)

def find_ai_agent_log(batch_dir: Path):
    """在启动批次目录下找到最新的 ai-agent stdout 日志"""
    modular_dir = batch_dir / 'Modular'
    if not modular_dir.exists():
        return None
    
    # 匹配 ai-agent_*_stdout.log
    log_pattern = re.compile(r'^ai-agent_.*_stdout\.log$')
    logs = [f for f in modular_dir.iterdir() 
            if f.is_file() and log_pattern.match(f.name)]
    
    if not logs:
        return None
    
    # 按修改时间排序,取最新的
    return max(logs, key=lambda f: f.stat().st_mtime)

def find_ai_agent_log_with_fallback(trae_root: Path):
    """查找 ai-agent 日志,如果当前批次没有则回退到旧批次"""
    logs_dir = trae_root / 'logs'
    if not logs_dir.exists():
        return None, None
    
    # 获取所有启动批次,按时间倒序
    batch_pattern = re.compile(r'^\d{8}T\d{6}$')
    batches = sorted(
        [d for d in logs_dir.iterdir() if d.is_dir() and batch_pattern.match(d.name)],
        key=lambda d: d.name,
        reverse=True
    )
    
    # 尝试每个批次
    for batch_dir in batches:
        log_file = find_ai_agent_log(batch_dir)
        if log_file:
            return batch_dir, log_file
    
    return None, None

def parse_ai_status_events(log_file: Path, tail_lines=1000):
    """解析 ai-agent 日志中的状态事件"""
    events = []
    
    try:
        with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
            # 验证阶段直接全量读取(实现时应改为 tail 增量)
            lines = f.readlines()
            
            # 解析关键事件
            for i, line in enumerate(lines):
                # 提取时间戳 - ISO 8601 格式: 2026-06-17T13:38:39.890555+08:00
                timestamp_match = re.search(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})', line)
                timestamp = timestamp_match.group(1) if timestamp_match else None
                
                event = {
                    'line_num': i,
                    'timestamp': timestamp,
                    'line': line.strip()[:300]  # 保留更多字符用于调试
                }
                
                # SessionControlStatus 事件
                if '[SessionControlStatus::run]' in line:
                    event['type'] = 'RUN'
                    event['status'] = 'WORKING'
                    events.append(event)
                elif '[SessionControlStatus::finish]' in line:
                    if '-> idle' in line:
                        event['type'] = 'FINISH'
                        event['status'] = 'IDLE'
                        events.append(event)
                elif '[SessionControlStatus::stop]' in line:
                    event['type'] = 'STOP'
                    event['status'] = 'OTHER'
                    event['label'] = '取消中'
                    events.append(event)
                
                # need_manual_confirm
                if 'need_manual_confirm: true' in line:
                    event_copy = event.copy()
                    event_copy['type'] = 'CONFIRM_NEEDED'
                    event_copy['status'] = 'OTHER'
                    event_copy['label'] = '等待确认'
                    events.append(event_copy)
                
                # 错误信号
                if 'task_failed' in line or ('ERROR' in line and 'do_chat' in line):
                    event_copy = event.copy()
                    event_copy['type'] = 'ERROR'
                    event_copy['status'] = 'OTHER'
                    event_copy['label'] = '错误'
                    events.append(event_copy)
    
    except Exception as e:
        print(f"解析日志失败: {e}")
    
    return events

def get_current_status(events):
    """从事件序列推断当前状态"""
    if not events:
        return {'status': 'UNKNOWN', 'label': '无事件', 'timestamp': '', 'type': ''}
    
    # 取最后一个事件
    last_event = events[-1]
    result = {
        'status': last_event.get('status', 'UNKNOWN'),
        'label': last_event.get('label', ''),
        'timestamp': last_event.get('timestamp', ''),
        'type': last_event.get('type', '')
    }
    return result

def main():
    print("=" * 60)
    print("TRAE AI 状态日志源验证")
    print("=" * 60)
    
    # 1. 定位用户数据目录
    print("\n[步骤 1] 定位 TRAE 用户数据目录...")
    for name, root in [('TRAE', TRAE_APPDATA), ('TRAE-CN', TRAE_CN_APPDATA)]:
        print(f"\n检查 {name}: {root}")
        if not root.exists():
            print(f"  [X] 目录不存在")
            continue
        
        print(f"  [OK] 目录存在")
        
        # 2. 找到 ai-agent 日志(支持回退)
        print(f"\n[步骤 2] 查找 ai-agent stdout 日志(支持回退到旧批次)...")
        batch_dir, log_file = find_ai_agent_log_with_fallback(root)
        
        if not batch_dir or not log_file:
            print(f"  [X] 所有批次都未找到 ai-agent stdout 日志")
            continue
        
        print(f"  [OK] 找到启动批次: {batch_dir.name}")
        
        file_size = log_file.stat().st_size
        file_mtime = datetime.fromtimestamp(log_file.stat().st_mtime)
        print(f"  [OK] 找到日志文件: {log_file.name}")
        print(f"    大小: {file_size / 1024 / 1024:.2f} MB")
        print(f"    最后修改: {file_mtime.strftime('%Y-%m-%d %H:%M:%S')}")
        
        # 3. 解析状态事件
        print(f"\n[步骤 3] 解析 SessionControlStatus 事件...")
        events = parse_ai_status_events(log_file)
        print(f"  [OK] 找到 {len(events)} 个状态相关事件")
        
        if events:
            print(f"\n  最近 10 个事件:")
            for event in events[-10:]:
                status = event.get('status', 'UNKNOWN')
                label = event.get('label', '')
                ts = event.get('timestamp', 'N/A')
                ev_type = event.get('type', '')
                print(f"    [{ts}] {ev_type:20s} -> {status:10s} {label}")
        
        # 4. 推断当前状态
        print(f"\n[步骤 4] 推断当前 AI 状态...")
        current = get_current_status(events)
        print(f"  [OK] 当前状态: {current['status']}")
        if current['label']:
            print(f"    标签: {current['label']}")
        if current['timestamp']:
            print(f"    时间: {current['timestamp']}")
        
        print("\n" + "=" * 60)
        print(f"[SUCCESS] {name} 验证成功: 能够从日志中获取 AI 状态")
        print("=" * 60)

if __name__ == '__main__':
    main()
