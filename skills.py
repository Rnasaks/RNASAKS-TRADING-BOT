"""Skill registry. 'planned' means not yet implemented; never imply otherwise."""
SKILLS = [
    ("Trader Scanner", "Top 50 USDT Spot pairs across 15m, 1h and 4h using closed candles", "available"),
    ("Trader News", "Source-linked news research with timestamps", "planned"),
    ("Trader Entry", "Conditional entry-zone education, not trade instructions", "planned"),
    ("Trader Exit", "Hypothetical stop/target scenario planning", "planned"),
    ("Trader Time Machine", "EMA regime historical simulation with costs", "available"),
    ("Trader Risk", "Risk limits, drawdown and exposure calculations", "available"),
    ("Trader Budget", "Position sizing and capital allocation arithmetic", "available"),
    ("Trader Broker", "Read-only review of a hypothetical trade plan; no broker connection", "planned"),
    ("Trader Alerts", "Telegram price and indicator alerts", "planned"),
    ("Trader Analyst", "Technical indicators and descriptive market structure", "available"),
    ("Trader Pelosi", "Separate US Congress public-disclosure research module", "planned"),
]

COMMAND_STATUS = {
    "scanner": "planned", "news": "planned", "entry": "planned", "exit": "planned",
    "alerts": "planned", "settings": "planned",
}
