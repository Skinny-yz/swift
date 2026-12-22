#!/usr/bin/env python3
"""Melhor comando com contador + !boost + !subcount -> Discord.

Usa o youtube_macro.py original sem alterar nada nele.
"""
import json, os, re, subprocess, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import youtube_macro as ym

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state.json"
BRT = timezone(timedelta(hours=-3))
DESKTOP_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
BOOST_EVERY = 260          # 4 min 20 s
SUBCOUNT_EVERY = 30 * 60
SAVE_EVERY = 5 * 60
WINDOWS = (0, 12)          # inicios (horario de Brasilia), 6h cada


def env(name, default=""):
    return os.getenv(name, "").strip() or default


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())   # se corromper, para (nao zera)
    return {"count": 0, "history": []}


def save_state(state, push=True):
    STATE.write_text(json.dumps(state))
    if not push or os.getenv("GITHUB_ACTIONS") != "true":
        return
    git = ["git", "-C", str(ROOT), "-c", "user.name=meu-bot",
           "-c", "user.email=meu-bot@users.noreply.github.com"]
    try:
        subprocess.run(git + ["add", "state.json"], check=True)
        if subprocess.run(git + ["diff", "--cached", "--quiet"]).returncode:
            subprocess.run(git + ["commit", "-qm", "estado [skip ci]"], check=True)
        subprocess.run(git + ["pull", "-q", "--rebase"], check=True)
        subprocess.run(git + ["push", "-q"], check=True)
    except subprocess.CalledProcessError as exc:
        print(f"Aviso: nao salvou o estado no GitHub: {exc}", flush=True)


def discord(payload):
    url = env("DISCORD_WEBHOOK_URL")
    if not url:
        return
    try:
        ym.http_request("POST", url, body=json.dumps(payload).encode(), headers={
            "Content-Type": "application/json",
            "User-Agent": "DiscordBot (https://github.com, 1.0)"})
    except Exception as exc:  # nunca derruba o bot (e nao imprime a URL)
        print(f"Aviso: webhook falhou ({type(exc).__name__})", flush=True)


def change(now, old, hours):
    diff = now - old
    pct = diff / old * 100 if old else 0
    return f"{diff:+,} ({pct:.3f}%) ~{round(diff / hours):,}/h"


def build_embed(history, value, t, handle):
    fields = [("Now", f"{value:,}")]
    if history:
        prev = history[-1]
        mins = max(1, round((t - prev["t"]) / 60))
        fields += [(f"Previous ({mins} min ago)", f"{prev['v']:,}"),
                   ("Change (Previous)", change(value, prev["v"], (t - prev["t"]) / 3600 or 1))]
        # leitura mais recente com pelo menos ~1h
        old = next((h for h in reversed(history) if t - h["t"] >= 3500), None)
        if old:
            hours = (t - old["t"]) / 3600
            fields += [(f"1h ({hours:.1f} h ago)", f"{old['v']:,}"),
                       ("Change (1h)", change(value, old["v"], hours))]
    return {"embeds": [{
        "title": "📊 Subcount (30 min)",
        "fields": [{"name": n, "value": v, "inline": False} for n, v in fields],
        "footer": {"text": f"Account 1 (@{handle})"},
        "timestamp": datetime.fromtimestamp(t, timezone.utc).isoformat(),
    }]}


def parse_subcount(author, text, handle):
    if author.lower().lstrip("@") != "nightbot":
        return None
    m = re.search(rf"@{re.escape(handle)}(?![\w.-]).*?subcount\D*?(\d[\d,.]*)", text, re.I)
    return int(re.sub(r"\D", "", m.group(1))) if m else None


class ChatReader:
    def __init__(self, bot, video_id):
        self.bot, self.video_id, self.token = bot, video_id, None

    def open(self):
        html = ym.http_get_text(
            f"{ym.ORIGIN}/live_chat?is_popout=1&v={self.video_id}",
            headers={"User-Agent": DESKTOP_UA, "Cookie": self.bot.cookie_header})
        data = ym.extract_json_assignment(html, "ytInitialData") or {}
        chat = (data.get("contents") or {}).get("liveChatRenderer") or {}
        try:  # "Chat ao vivo" (todas as mensagens), nao "Principais"
            items = chat["header"]["liveChatHeaderRenderer"]["viewSelector"][
                "sortFilterSubMenuRenderer"]["subMenuItems"]
            self.token = items[1]["continuation"]["reloadContinuationData"]["continuation"]
        except (KeyError, IndexError):
            self.token = ym.extract_live_chat_continuation(html)
        if not self.token:
            raise ym.BotError("Nao achei o chat (live offline?)")

    def poll(self):
        data = self.bot.innertube("live_chat/get_live_chat",
                                  {"continuation": self.token}, authed=True)
        chat = (data.get("continuationContents") or {}).get("liveChatContinuation") or {}
        for c in chat.get("continuations") or []:
            for v in c.values():
                if isinstance(v, dict) and v.get("continuation"):
                    self.token = v["continuation"]
        for a in chat.get("actions") or []:
            r = ((a.get("addChatItemAction") or {}).get("item") or {}).get(
                "liveChatTextMessageRenderer")
            if r:
                text = "".join(x.get("text", "") for x in r.get("message", {}).get("runs", []))
                yield r.get("authorName", {}).get("simpleText", ""), text


def run_seconds():
    """Na agenda, para as 06:00 / 18:00 mesmo se o GitHub atrasar o inicio."""
    limit = float(env("DURATION_MINUTES", "355")) * 60
    if env("JANELA") != "true":
        return limit
    now = datetime.now(BRT)
    for start in WINDOWS:
        if start <= now.hour < start + 6:
            end = now.replace(hour=start + 6, minute=0, second=0, microsecond=0)
            return min(limit, (end - now).total_seconds())
    return 0


def main():
    handle = env("YT_HANDLE", "Skinnyy07").lstrip("@")
    interval = max(1.0, float(env("INTERVAL_SECONDS", "3")))
    total = run_seconds()
    if total <= 0:
        print("Fora do horario, saindo.")
        return
    bot = ym.YouTubeMacro(cookie_header=env("YOUTUBE_COOKIES"))
    video_id, channel_id, _ = bot.resolve_ids(env("YT_VIDEO"), env("YT_CHANNEL"))
    reader = ChatReader(bot, video_id)
    state = load_state()

    start = time.monotonic()
    next_boost, next_sub, next_save = start, start + 15, start + SAVE_EVERY
    waiting_until, fails = 0.0, 0
    try:
        while time.monotonic() - start < total:
            now = time.monotonic()
            try:
                if now >= next_boost:
                    bot.send_message(channel_id, video_id, "!boost")
                    next_boost = time.monotonic() + BOOST_EVERY
                    print("!boost", flush=True)
                elif now >= next_sub:
                    next_sub = now + SUBCOUNT_EVERY
                    reader.open()
                    bot.send_message(channel_id, video_id, "!subcount")
                    waiting_until = time.monotonic() + 90
                    print("!subcount", flush=True)
                else:
                    _, best = ym.get_best_command()
                    msg = f"{best['chat_cmd']} {state['count'] + 1}"
                    bot.send_message(channel_id, video_id, msg)
                    state["count"] += 1
                    print(msg, flush=True)
                fails = 0
            except Exception as exc:
                fails += 1
                print(f"Erro: {exc}", flush=True)
                if fails == 10:
                    discord({"content": f"⚠️ Bot com 10 erros seguidos: {str(exc)[:300]}"})
                time.sleep(min(60, 5 * fails))

            time.sleep(interval)

            if waiting_until:
                try:
                    for author, text in reader.poll():
                        value = parse_subcount(author, text, handle)
                        if value is not None:
                            t = time.time()
                            discord(build_embed(state["history"], value, t, handle))
                            state["history"] = (state["history"] + [{"t": t, "v": value}])[-500:]
                            waiting_until = 0.0
                            save_state(state)
                            break
                except Exception as exc:
                    print(f"Erro lendo chat: {exc}", flush=True)
                if waiting_until and time.monotonic() > waiting_until:
                    print("Nightbot nao respondeu ao !subcount", flush=True)
                    waiting_until = 0.0

            if time.monotonic() >= next_save:
                save_state(state)
                next_save = time.monotonic() + SAVE_EVERY
    finally:
        save_state(state)


if __name__ == "__main__":
    main()
