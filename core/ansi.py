import re

ANSI_MAP = {
    "{red}": "\033[1;31m",
    "{green}": "\033[1;32m",
    "{yellow}": "\033[1;33m",
    "{blue}": "\033[1;34m",
    "{magenta}": "\033[1;35m",
    "{cyan}": "\033[1;36m",
    "{white}": "\033[1;37m",
    "{gray}": "\033[0;37m",
    "{bold}": "\033[1m",
    "{reset}": "\033[0m",
}

IRC_MAP = {
    "{red}": "\x0304",
    "{green}": "\x0303",
    "{yellow}": "\x0308",
    "{blue}": "\x0302",
    "{magenta}": "\x0306",
    "{cyan}": "\x0311",
    "{white}": "\x0300",
    "{gray}": "\x0314",
    "{bold}": "\x02",
    "{reset}": "\x0f",
}

def format_text(text: str, mode: str = "ansi") -> str:
    mapping = ANSI_MAP if mode == "ansi" else IRC_MAP
    for tag, code in mapping.items():
        text = text.replace(tag, code)
    return text + mapping["{reset}"]

def strip_tags(text: str) -> str:
    return re.sub(r"\{[a-z]+\}", "", text)

