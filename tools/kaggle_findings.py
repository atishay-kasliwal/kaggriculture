"""Replay-derived Kaggle game findings shared by sync and dashboard code."""

import json


DIRECTION_ACTIONS = {"PASS", "NORTH", "SOUTH", "EAST", "WEST"}


def dump_json(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True)


def split_compound_action(text):
    if not text:
        return []
    return [part.strip() for part in str(text).split("|") if part.strip()]


def meaningful_actions(farmer, market, hands):
    actions = []
    if farmer and farmer != "PASS":
        actions.append(farmer)
    actions.extend(split_compound_action(market))
    for part in split_compound_action(hands):
        if part not in DIRECTION_ACTIONS:
            actions.append(part)
    return actions


def opening_style(actions):
    text = " | ".join(part.upper() for part in actions if part)
    if "BUY_SEED MELON" in text or "PLANT MELON" in text:
        return "Melon rush"
    if "BUY_ANIMAL GOOSE" in text or "PLACE GOOSE" in text or "BUILD_COOP" in text:
        if "PLANT WHEAT" in text or "BUY_SEED WHEAT" in text or "BUY_PRODUCT WHEAT" in text:
            return "Goose + crop opener"
        return "Goose opener"
    if "BUILD_PASTURE" in text or "BUY_ANIMAL COW" in text or "BUY_ANIMAL SHEEP" in text:
        if text.count("HIRE") >= 3:
            return "Multi-worker pasture opener"
        return "Pasture livestock opener"
    if "PLANT STRAWBERRY" in text or "BUY_SEED STRAWBERRY" in text:
        return "Strawberry opener"
    if "PLANT WHEAT" in text or "BUY_SEED WHEAT" in text:
        return "Wheat crop opener"
    if "PLANT CARROT" in text or "BUY_SEED CARROT" in text:
        return "Carrot opener"
    return "Mixed opener"


def opening_signature(actions, limit=4):
    signature = []
    for action in actions:
        if not action or action == "PASS" or action in signature:
            continue
        signature.append(action)
        if len(signature) >= limit:
            break
    return signature


def diagnosis_title(result, our_style, opponent_style, first_trailing_day, biggest_swing_value):
    if result == "loss":
        if "Pasture" in our_style and opponent_style == "Melon rush":
            return "Tempo loss to melon rush"
        if "Pasture" in our_style and "Goose" in opponent_style:
            return "Slow livestock opener punished"
        if first_trailing_day is not None and first_trailing_day <= 1:
            return "Opening tempo lost immediately"
        if biggest_swing_value is not None and biggest_swing_value <= -6000:
            return "Midgame swing broke the run"
        return "Loss pattern recorded"
    if result == "win":
        if opponent_style == "Melon rush":
            return "Punished melon greed"
        if "Goose" in our_style:
            return "Bird tempo line held"
        if "Melon" in our_style:
            return "Premium crop line landed"
        return "Winning line held"
    return "Drawn resource race"


def lesson_lines(result, our_style, opponent_style, first_trailing_day, first_leading_day,
                 biggest_swing_day, biggest_swing_value):
    lines = []
    if result == "loss":
        if "Pasture" in our_style and opponent_style != "Pasture livestock opener":
            lines.append("We invested in livestock infrastructure before first income while the opponent started a faster cash engine.")
        if first_trailing_day is not None and first_trailing_day <= 1:
            lines.append(f"We were already trailing in cash by day {first_trailing_day}, so the opening never established tempo.")
        elif biggest_swing_day is not None and biggest_swing_value is not None and biggest_swing_value <= -4000:
            lines.append(f"The decisive swing hit on day {biggest_swing_day}, when the cash gap moved {biggest_swing_value:+,.0f}.")
        if opponent_style == "Melon rush":
            lines.append("This replay lines up with a melon payout spike, which means we did not punish a greedy crop line early enough.")
        if opponent_style == "Goose + crop opener":
            lines.append("The goose-plus-crop line compounded sooner than our animal loop, so we were racing a faster early economy.")
    elif result == "win":
        if first_leading_day is not None and first_leading_day <= 1:
            lines.append(f"We grabbed the lead by day {first_leading_day} and kept the opponent on the back foot.")
        if opponent_style == "Melon rush":
            lines.append("We survived the early crop investment window and denied the big melon payout from deciding the game.")
        if "Goose" in our_style:
            lines.append("The early goose economy produced fast enough to hold initiative.")
        if biggest_swing_day is not None and biggest_swing_value is not None and biggest_swing_value >= 4000:
            lines.append(f"The position broke open on day {biggest_swing_day}, when the cash gap swung {biggest_swing_value:+,.0f} in our favor.")
    else:
        lines.append("Neither side found a decisive compounding edge, so the game stayed close into the endgame.")
    return lines[:3] or ["Replay captured, but no strong recurring lesson stood out from this game yet."]


def diagnosis_summary(result, our_style, opponent_style, reward_delta, first_trailing_day, first_leading_day):
    if result == "loss":
        if first_trailing_day is not None:
            return (
                f"{our_style} lost {reward_delta:+,.0f} against {opponent_style}, "
                f"and the cash race turned negative by day {first_trailing_day}."
            )
        return f"{our_style} lost {reward_delta:+,.0f} into {opponent_style}."
    if result == "win":
        if first_leading_day is not None:
            return (
                f"{our_style} beat {opponent_style} by {reward_delta:+,.0f}, "
                f"with the lead established by day {first_leading_day}."
            )
        return f"{our_style} finished ahead of {opponent_style} by {reward_delta:+,.0f}."
    return f"{our_style} and {opponent_style} finished level."


def analyze_episode_steps(step_rows, result, reward_delta):
    opening_window = [row for row in step_rows if 1 <= row[0] <= 24]
    our_actions = []
    opponent_actions = []
    for _step, _day, our_farmer, our_market, our_hands, opp_farmer, opp_market, opp_hands, _our_money, _opp_money in opening_window:
        our_actions.extend(meaningful_actions(our_farmer, our_market, our_hands))
        opponent_actions.extend(meaningful_actions(opp_farmer, opp_market, opp_hands))

    our_style = opening_style(our_actions)
    opponent_style = opening_style(opponent_actions)

    daily_gap = {}
    for _step, day, _our_farmer, _our_market, _our_hands, _opp_farmer, _opp_market, _opp_hands, our_money, opp_money in step_rows:
        if our_money is None or opp_money is None:
            continue
        daily_gap[day] = (our_money - opp_money)
    gaps = sorted((day, gap) for day, gap in daily_gap.items())

    first_trailing_day = next((day for day, gap in gaps if gap < 0), None)
    first_leading_day = next((day for day, gap in gaps if gap > 0), None)
    if gaps:
        peak_gap_day, peak_gap = max(gaps, key=lambda item: item[1])
        trough_gap_day, trough_gap = min(gaps, key=lambda item: item[1])
    else:
        peak_gap_day, peak_gap = None, 0.0
        trough_gap_day, trough_gap = None, 0.0

    biggest_swing_day = None
    biggest_swing_value = None
    for (_prev_day, prev_gap), (day, gap) in zip(gaps, gaps[1:]):
        swing = gap - prev_gap
        if biggest_swing_value is None or abs(swing) > abs(biggest_swing_value):
            biggest_swing_day = day
            biggest_swing_value = swing

    title = diagnosis_title(result, our_style, opponent_style, first_trailing_day, biggest_swing_value)
    summary = diagnosis_summary(
        result, our_style, opponent_style, reward_delta, first_trailing_day, first_leading_day
    )
    lessons = lesson_lines(
        result, our_style, opponent_style, first_trailing_day, first_leading_day,
        biggest_swing_day, biggest_swing_value,
    )

    return {
        "finding_status": "replay_backed",
        "diagnosis_title": title,
        "diagnosis_summary": summary,
        "our_opening_style": our_style,
        "opponent_opening_style": opponent_style,
        "our_signature_json": dump_json(opening_signature(our_actions)),
        "opponent_signature_json": dump_json(opening_signature(opponent_actions)),
        "daily_gap_json": dump_json([{"day": day, "gap": gap} for day, gap in gaps]),
        "first_trailing_day": first_trailing_day,
        "first_leading_day": first_leading_day,
        "peak_gap_day": peak_gap_day,
        "peak_gap": peak_gap,
        "trough_gap_day": trough_gap_day,
        "trough_gap": trough_gap,
        "biggest_swing_day": biggest_swing_day,
        "biggest_swing_value": biggest_swing_value,
        "lesson_1": lessons[0] if len(lessons) > 0 else None,
        "lesson_2": lessons[1] if len(lessons) > 1 else None,
        "lesson_3": lessons[2] if len(lessons) > 2 else None,
    }


def metadata_only_finding(result, reward_delta, our_reward, opponent_reward):
    verdict = "win" if result == "win" else ("loss" if result == "loss" else "tie")
    return {
        "finding_status": "metadata_only",
        "diagnosis_title": f"Replay pending: {verdict.title()} captured",
        "diagnosis_summary": (
            f"Outcome metadata is stored ({our_reward:,.0f} vs {opponent_reward:,.0f}, {reward_delta:+,.0f}), "
            "but a replay-backed breakdown has not been synced yet."
        ) if our_reward is not None and opponent_reward is not None else "Outcome metadata is stored, but replay analysis is still pending.",
        "our_opening_style": None,
        "opponent_opening_style": None,
        "our_signature_json": "[]",
        "opponent_signature_json": "[]",
        "daily_gap_json": "[]",
        "first_trailing_day": None,
        "first_leading_day": None,
        "peak_gap_day": None,
        "peak_gap": None,
        "trough_gap_day": None,
        "trough_gap": None,
        "biggest_swing_day": None,
        "biggest_swing_value": None,
        "lesson_1": None,
        "lesson_2": None,
        "lesson_3": None,
    }
