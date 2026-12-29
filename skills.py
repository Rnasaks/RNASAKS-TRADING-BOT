"""Skill registry. 'planned' means not yet implemented; never imply otherwise."""
SKILLS = [
    ("Trader Scanner", "Crypto market scanning and setup context", "planned"),
    ("Trader News", "Source-linked news research with timestamps", "planned"),
    ("Trader Entry", "Conditional entry-zone education, not trade instructions", "planned"),
    ("Trader Exit", "Hypothetical stop/target scenario planning", "planned"),
    ("Trader Time Machine", "Historical backtesting", "planned"),
    ("Trader Risk", "Risk limits, drawdown and exposure calculations", "available"),
    ("Trader Budget", "Position sizing and capital allocation arithmetic", "available"),
    ("Trader Broker", "Read-only review of a hypothetical trade plan; no broker connection", "planned"),
    ("Trader Alerts", "Telegram price and indicator alerts", "planned"),
    ("Trader Analyst", "Technical indicators and descriptive market structure", "available"),
    ("Trader Pelosi", "Separate US Congress public-disclosure research module", "planned"),
]

COMMAND_STATUS = {
    "paper": "planned", "backtest": "planned", "news": "planned",
    "entry": "planned", "exit": "planned", "alerts": "planned",
    "journal": "planned", "ai": "planned", "settings": "planned",
}
