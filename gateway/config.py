from arcade import setting
MIN_PASSWORD = 10
MAX_PASSWORD = 256
USERNAME_PATTERN = r"[A-Za-z0-9_]{3,20}"
RESERVED_NAMES = {"admin", "root", "moderator", "administrator", "support", "system", "gateway", "arcade", "staff"}
BLOCKED_NAME_PARTS = {"fuck", "shit", "bitch", "cunt", "nigger", "faggot", "nazi", "porn", "rape"}
COMMON_PASSWORDS = {
    "password123", "1234567890", "qwertyuiop", "password1234", "12345678910", "123456789a",
    "iloveyou123", "qwerty12345", "1q2w3e4r5t", "abcdefghij", "0987654321", "1111111111",
    "passw0rd123", "welcome123", "letmein1234", "football123", "monkey12345", "princess123",
    "sunshine123", "dragon12345", "baseball123", "superman123", "trustno1234", "aaaaaaaaaa",
    "zaq12wsxcde", "asdfghjkl1", "qwerty123456", "administrator", "changeme123", "password!!",
}
RESET_MINUTES = 30
SITE_URL = setting("SITE_URL", "http://localhost:3100").rstrip("/")

ACCESS_MINUTES = 15
REFRESH_DAYS = 7
JWT_ALGORITHM = "HS256"
LIMITS = {
    "login": (5, 900),
    "register": (5, 3600),
    "forgot": (3, 3600),
    "action": (30, 60),
    "view": (120, 60),
    "new_game": (10, 3600),
    "board": (60, 60),
}
DAILY_MODEL_ACTIONS = 300

ACCESS_COOKIE = "arcade_access"
REFRESH_COOKIE = "arcade_refresh"
COOKIE_SAMESITE = "lax"
