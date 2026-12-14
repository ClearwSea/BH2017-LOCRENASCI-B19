"""Season boundaries and account-local Endless clocks."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


MAX_INTERACTION_GAP = 120


def calendar(now):
    """Return the half-open period at Monday or Thursday 04:00 Shanghai time."""
    current = datetime.fromtimestamp(now, ZoneInfo('Asia/Shanghai'))
    day = current.replace(hour=4, minute=0, second=0, microsecond=0)
    if current < day:
        day -= timedelta(days=1)
    weekday = day.weekday()
    days_since_start = min(weekday, (weekday - 3) % 7)
    begin = day - timedelta(days=days_since_start)
    end = begin + timedelta(days=3 if begin.weekday() == 0 else 4)
    return int(begin.timestamp()), int(end.timestamp())


def _world_time(s, now):
    begin, end = s.get('begin'), s.get('end')
    if type(begin) is not int or type(end) is not int or begin >= end:
        return now
    # A saved timestamp outside its own season cannot be a world-clock sample.
    # The season itself is still a valid boundary when the wall clock rolls back.
    saved = s.get('world_time')
    if type(saved) is int and begin <= saved < end:
        return max(now, saved)
    return max(now, begin)


def effective_now(a, now):
    """Keep the current season and its world-clock watermark on clock rollback."""
    return _world_time(a.get('endless_runtime') or {}, int(now))


def tick(s, now, session_id=None):
    """Sample wall time and return elapsed player interaction seconds.

    A new session or a gap over two minutes starts a new sample. Rollback
    preserves the last sample so catching up cannot count the same time twice.
    """
    now = int(now)
    s['world_time'] = _world_time(s, now)
    s.setdefault('interaction_time', 0)
    if session_id is None:
        s.pop('interaction_session_id', None)
        s.pop('interaction_sample_time', None)
        return s['interaction_time']

    sample = s.get('interaction_sample_time')
    if s.get('interaction_session_id') != session_id or type(sample) is not int:
        s['interaction_session_id'] = session_id
        s['interaction_sample_time'] = now
    elif now > sample:
        delta = now - sample
        if delta <= MAX_INTERACTION_GAP:
            s['interaction_time'] += delta
        s['interaction_sample_time'] = now
    return s['interaction_time']


def reset_group(s):
    """Discard group-specific simulation and ranking state in place."""
    for field in ('turn', 'decision_at', 'retry_at', 'safe_until', 'updates', 'bombed_num', 'burst_bomb_num', 'traps', 'display_temperature', 'climate_opponents', 'best_floor33_seconds',
                  'simulated_war_sequence', 'next_simulated_war', 'entry_war_count'):
        s.pop(field, None)
    s.update(
        bots=[], wars=[], bombs=[], bot_penalties={}, cooldowns={},
        progress_time=s.get('world_time', s['begin']), last_end=None,
    )
