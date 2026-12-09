
import pygame
import random
import sys

# ============================================================
# ENGLISH PARADISE 
# SINGLE PLAYER | MULTIPLAYER | RANDOM QUESTIONS
# EASY -> MEDIUM -> HARD
# ============================================================

pygame.init()

WIDTH, HEIGHT = 1280, 800
FPS = 60
HOVER_TIME = 2000
QUESTIONS_PER_LEVEL = 6

screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.SCALED)
pygame.display.set_caption("ENGLISH PARADISE ")
clock = pygame.time.Clock()

# ============================================================
# COLORS
# ============================================================

BG_TOP = (8, 12, 40)
BG_BOTTOM = (48, 18, 75)

PANEL = (25, 32, 68)
BUTTON = (43, 53, 100)
BUTTON_HOVER = (75, 90, 155)

WHITE = (255, 255, 255)
MUTED = (190, 195, 220)

CYAN = (0, 225, 210)
ORANGE = (255, 170, 65)
PINK = (255, 100, 160)
GREEN = (65, 225, 140)
RED = (255, 80, 100)
YELLOW = (255, 220, 80)
PURPLE = (175, 120, 255)

PLAYER_COLORS = [CYAN, PINK, ORANGE]

# Create gradient background once for better performance
background = pygame.Surface((WIDTH, HEIGHT))

for y in range(HEIGHT):
    ratio = y / max(1, HEIGHT - 1)

    r = int(BG_TOP[0] + (BG_BOTTOM[0] - BG_TOP[0]) * ratio)
    g = int(BG_TOP[1] + (BG_BOTTOM[1] - BG_TOP[1]) * ratio)
    b = int(BG_TOP[2] + (BG_BOTTOM[2] - BG_TOP[2]) * ratio)

    pygame.draw.line(
        background,
        (r, g, b),
        (0, y),
        (WIDTH, y)
    )

# Decorative dots
for i in range(65):
    x = (i * 137) % WIDTH
    y = (i * 83) % HEIGHT
    pygame.draw.circle(background, (65, 65, 125), (x, y), 2)

# ============================================================
# FONTS
# ============================================================

font_small = pygame.font.SysFont("Arial", 17, bold=True)
font_medium = pygame.font.SysFont("Arial", 23, bold=True)
font_large = pygame.font.SysFont("Arial", 34, bold=True)
font_title = pygame.font.SysFont("Arial", 52, bold=True)

# ============================================================
# LEVELS AND CATEGORIES
# ============================================================

LEVELS = ["EASY", "MEDIUM", "HARD"]
MODES = ["ALPHABET", "VOCABULARY", "SPELLING", "GRAMMAR"]

# Each question:
# ("Question", ["Option A", "Option B", "Option C"], correct_index)

QUESTION_BANK = {

    # ========================================================
    # EASY LEVEL
    # ========================================================

    "EASY": {

        "ALPHABET": [
            ("Which letter comes after A?", ["B", "C", "D"], 0),
            ("Which letter comes before D?", ["B", "C", "E"], 1),
            ("Which is the first letter?", ["Z", "A", "M"], 1),
            ("Which letter comes after M?", ["L", "N", "O"], 1),
            ("Which is a vowel?", ["B", "E", "T"], 1),
            ("Which letter comes before Z?", ["X", "Y", "W"], 1),

            ("Which letter comes after C?", ["D", "E", "F"], 0),
            ("Which letter comes before F?", ["E", "G", "D"], 0),
            ("Which is the second vowel?", ["A", "E", "I"], 1),
            ("Which letter comes after X?", ["W", "Y", "Z"], 1),
            ("Which letter comes after P?", ["Q", "R", "S"], 0),
            ("Which letter comes before K?", ["J", "L", "M"], 0),
            ("Which is the last letter?", ["X", "Y", "Z"], 2),
            ("Which letter is between A and C?", ["B", "D", "E"], 0),
            ("Which is a consonant?", ["A", "E", "B"], 2),
            ("Which letter comes after T?", ["S", "U", "V"], 1),
        ],

        "VOCABULARY": [
            ("Opposite of HOT?", ["COLD", "WARM", "HEAT"], 0),
            ("Synonym of HAPPY?", ["SAD", "GLAD", "ANGRY"], 1),
            ("Plural of CAT?", ["CATS", "CATES", "CAT"], 0),
            ("Opposite of BIG?", ["LARGE", "SMALL", "HUGE"], 1),
            ("Meaning of QUICK?", ["FAST", "SLOW", "LATE"], 0),
            ("Opposite of RICH?", ["POOR", "WEALTHY", "MONEY"], 0),

            ("Opposite of HAPPY?", ["SAD", "GLAD", "JOYFUL"], 0),
            ("Synonym of SMALL?", ["LITTLE", "BIG", "TALL"], 0),
            ("Opposite of DAY?", ["SUN", "NIGHT", "LIGHT"], 1),
            ("Meaning of BEAUTIFUL?", ["UGLY", "PRETTY", "BAD"], 1),
            ("Opposite of UP?", ["DOWN", "HIGH", "TOP"], 0),
            ("Synonym of FAST?", ["QUICK", "SLOW", "LATE"], 0),
            ("Opposite of GOOD?", ["BEST", "BAD", "NICE"], 1),
            ("Meaning of BEGIN?", ["START", "FINISH", "STOP"], 0),
            ("Synonym of SMART?", ["CLEVER", "DULL", "WEAK"], 0),
            ("Opposite of OPEN?", ["CLOSE", "START", "BEGIN"], 0),
        ],

        "SPELLING": [
            ("Choose correct spelling", ["APPLE", "APPEL", "APLE"], 0),
            ("Choose correct spelling", ["SCHOOL", "SKOOL", "SCOL"], 0),
            ("Choose correct spelling", ["FRIEND", "FREIND", "FRIENDD"], 0),
            ("Choose correct spelling", ["BOOK", "BOOCK", "BOK"], 0),
            ("Choose correct spelling", ["TEACHER", "TEACHAR", "TECHER"], 0),
            ("Choose correct spelling", ["MARKET", "MARKIT", "MARCKET"], 0),

            ("Choose correct spelling", ["BANANA", "BANANNA", "BANNA"], 0),
            ("Choose correct spelling", ["PENCIL", "PENCILE", "PENSIL"], 0),
            ("Choose correct spelling", ["COMPUTER", "COMPUTAR", "COMPUTOR"], 0),
            ("Choose correct spelling", ["GARDEN", "GARDAN", "GARDIN"], 0),
            ("Choose correct spelling", ["MOTHER", "MOTHR", "MUTHER"], 0),
            ("Choose correct spelling", ["FATHER", "FATHAR", "FATHUR"], 0),
            ("Choose correct spelling", ["WINDOW", "WINDO", "WINDOWE"], 0),
            ("Choose correct spelling", ["FLOWER", "FLOVER", "FLOAR"], 0),
            ("Choose correct spelling", ["TABLE", "TABBLE", "TABEL"], 0),
            ("Choose correct spelling", ["WATER", "WATTER", "WATAR"], 0),
        ],

        "GRAMMAR": [
            ("Correct article: ___ Apple", ["A", "AN", "THE"], 1),
            ("Past tense of GO?", ["GOES", "WENT", "GOING"], 1),
            ("She ___ a student.", ["AM", "ARE", "IS"], 2),
            ("Plural of MOUSE?", ["MOUSES", "MICE", "MOUSE"], 1),
            ("I ___ playing.", ["AM", "IS", "ARE"], 0),
            ("They ___ happy.", ["IS", "AM", "ARE"], 2),

            ("He ___ my brother.", ["IS", "ARE", "AM"], 0),
            ("I ___ a book.", ["HAS", "HAVE", "HAVING"], 1),
            ("They ___ students.", ["IS", "ARE", "AM"], 1),
            ("___ sun rises in the east.", ["A", "AN", "THE"], 2),
            ("She ___ beautiful.", ["IS", "ARE", "AM"], 0),
            ("We ___ friends.", ["IS", "ARE", "AM"], 1),
            ("Past tense of PLAY?", ["PLAYED", "PLAYS", "PLAYING"], 0),
            ("Choose the pronoun.", ["RUN", "HE", "BOOK"], 1),
            ("I ___ from India.", ["IS", "AM", "ARE"], 1),
            ("Plural of CHILD?", ["CHILDS", "CHILDREN", "CHILD"], 1),
        ],
    },

    # ========================================================
    # MEDIUM LEVEL
    # ========================================================

    "MEDIUM": {

        "ALPHABET": [
            ("How many vowels are in English?", ["4", "5", "6"], 1),
            ("Which letter is 5th?", ["D", "E", "F"], 1),
            ("Which letter comes after Q?", ["P", "R", "S"], 1),
            ("Which is the 10th letter?", ["I", "J", "K"], 1),
            ("Which letter is between L and N?", ["M", "O", "K"], 0),
            ("How many English letters are there?", ["24", "25", "26"], 2),

            ("Which letter is 15th?", ["N", "O", "P"], 1),
            ("Which letter comes 2 places after M?", ["N", "O", "P"], 1),
            ("Which letter is between R and T?", ["S", "U", "Q"], 0),
            ("Which letter is 7th?", ["F", "G", "H"], 1),
            ("Which letter comes before P?", ["N", "O", "Q"], 1),
            ("Which letter is 12th?", ["K", "L", "M"], 1),
            ("Which letter comes 3 places after A?", ["C", "D", "E"], 1),
            ("Which letter is 22nd?", ["U", "V", "W"], 1),
            ("Which letter comes before S?", ["R", "T", "Q"], 0),
            ("Which letter is 25th?", ["X", "Y", "Z"], 1),
        ],

        "VOCABULARY": [
            ("Synonym of BRAVE?", ["AFRAID", "COURAGEOUS", "WEAK"], 1),
            ("Opposite of ANCIENT?", ["OLD", "NEW", "PAST"], 1),
            ("Meaning of ENORMOUS?", ["TINY", "HUGE", "SHORT"], 1),
            ("Synonym of BEGIN?", ["START", "STOP", "END"], 0),
            ("Opposite of GENEROUS?", ["KIND", "SELFISH", "HELPFUL"], 1),
            ("Meaning of RAPID?", ["SLOW", "QUICK", "QUIET"], 1),

            ("Synonym of INTELLIGENT?", ["CLEVER", "FOOLISH", "WEAK"], 0),
            ("Opposite of VICTORY?", ["SUCCESS", "DEFEAT", "WIN"], 1),
            ("Meaning of ENORMOUS?", ["HUGE", "TINY", "SHORT"], 0),
            ("Opposite of EXPENSIVE?", ["COSTLY", "CHEAP", "VALUABLE"], 1),
            ("Synonym of ASSIST?", ["HELP", "HARM", "STOP"], 0),
            ("Opposite of PERMANENT?", ["FIXED", "TEMPORARY", "STABLE"], 1),
            ("Meaning of ANXIOUS?", ["WORRIED", "HAPPY", "CALM"], 0),
            ("Synonym of POLITE?", ["RUDE", "COURTEOUS", "ANGRY"], 1),
            ("Opposite of INCLUDE?", ["CONTAIN", "EXCLUDE", "ADD"], 1),
            ("Meaning of OBSERVE?", ["IGNORE", "NOTICE", "FORGET"], 1),
        ],

        "SPELLING": [
            ("Choose correct spelling", ["BEAUTIFUL", "BEUTIFUL", "BEAUTIFULL"], 0),
            ("Choose correct spelling", ["KNOWLEDGE", "KNOWLEGE", "NOWLEDGE"], 0),
            ("Choose correct spelling", ["ELEPHANT", "ELEFANT", "ELIPHANT"], 0),
            ("Choose correct spelling", ["LANGUAGE", "LANGUJE", "LANGUGE"], 0),
            ("Choose correct spelling", ["NECESSARY", "NECESARY", "NECCESSARY"], 0),
            ("Choose correct spelling", ["DIFFERENT", "DIFERENT", "DIFFRENT"], 0),

            ("Choose correct spelling", ["ACHIEVEMENT", "ACHEIVEMENT", "ACHIVEMENT"], 0),
            ("Choose correct spelling", ["EXPERIENCE", "EXPERIANCE", "EXPERENCE"], 0),
            ("Choose correct spelling", ["GOVERNMENT", "GOVERMENT", "GOVARNMENT"], 0),
            ("Choose correct spelling", ["CALENDAR", "CALENDER", "CALANDAR"], 0),
            ("Choose correct spelling", ["FEBRUARY", "FEBUARY", "FEBRURY"], 0),
            ("Choose correct spelling", ["LIBRARY", "LIBRERY", "LIBRARRY"], 0),
            ("Choose correct spelling", ["SEPARATE", "SEPERATE", "SEPARAT"], 0),
            ("Choose correct spelling", ["BUSINESS", "BUISNESS", "BUSNESS"], 0),
            ("Choose correct spelling", ["ADDRESS", "ADRESS", "ADDRES"], 0),
            ("Choose correct spelling", ["SURPRISE", "SURPRIZE", "SUPRISE"], 0),
        ],

        "GRAMMAR": [
            ("He ___ football every day.", ["PLAY", "PLAYS", "PLAYING"], 1),
            ("Past tense of EAT?", ["ATE", "EATEN", "EATS"], 0),
            ("She ___ to school daily.", ["GO", "GOES", "GOING"], 1),
            ("I have ___ orange.", ["A", "AN", "THE"], 1),
            ("We ___ studying English.", ["IS", "AM", "ARE"], 2),
            ("Choose the correct pronoun.", ["HIM", "HE", "HIS"], 1),

            ("They have ___ their work.", ["FINISH", "FINISHED", "FINISHING"], 1),
            ("She ___ singing now.", ["IS", "ARE", "AM"], 0),
            ("I ___ him yesterday.", ["SEE", "SAW", "SEEN"], 1),
            ("He ___ here since morning.", ["IS", "HAS BEEN", "WAS"], 1),
            ("Choose the correct preposition.", ["IN", "AT", "ON"], 0),
            ("The boys ___ playing.", ["IS", "ARE", "AM"], 1),
            ("She is taller ___ me.", ["THAN", "THEN", "TO"], 0),
            ("Past participle of WRITE?", ["WROTE", "WRITTEN", "WRITING"], 1),
            ("Neither Ram nor Shyam ___ present.", ["ARE", "IS", "WERE"], 1),
            ("I prefer tea ___ coffee.", ["THAN", "TO", "FROM"], 1),
        ],
    },

    # ========================================================
    # HARD LEVEL
    # ========================================================

    "HARD": {

        "ALPHABET": [
            ("Which letter is 13th?", ["L", "M", "N"], 1),
            ("Which letter is 20th?", ["S", "T", "U"], 1),
            ("How many consonants are there?", ["20", "21", "22"], 1),
            ("Which letter is 3 places after G?", ["I", "J", "K"], 2),
            ("Which is the last letter?", ["X", "Y", "Z"], 2),
            ("Which letter is 8 places before R?", ["I", "J", "K"], 1),

            ("What is the 18th letter?", ["Q", "R", "S"], 1),
            ("How many letters are before M?", ["11", "12", "13"], 0),
            ("Which letter is 4 places after P?", ["S", "T", "U"], 1),
            ("Which letter is 9th?", ["H", "I", "J"], 1),
            ("Which letter is 23rd?", ["V", "W", "X"], 1),
            ("Which letter is 6 places before Z?", ["S", "T", "U"], 1),
            ("Which letter is exactly halfway between A and Z?", ["M", "N", "O"], 1),
            ("How many letters are after T?", ["5", "6", "7"], 0),
            ("Which letter is 5 places before M?", ["G", "H", "I"], 1),
            ("Which letter is 3 places before W?", ["S", "T", "U"], 2),
        ],

        "VOCABULARY": [
            ("Synonym of INTELLIGENT?", ["CLEVER", "LAZY", "WEAK"], 0),
            ("Opposite of OPTIMISTIC?", ["HOPEFUL", "PESSIMISTIC", "HAPPY"], 1),
            ("Meaning of RELUCTANT?", ["UNWILLING", "EXCITED", "READY"], 0),
            ("Synonym of ABUNDANT?", ["SCARCE", "PLENTIFUL", "EMPTY"], 1),
            ("Opposite of TRANSPARENT?", ["CLEAR", "OPAQUE", "BRIGHT"], 1),
            ("Meaning of FRAGILE?", ["STRONG", "DELICATE", "HEAVY"], 1),

            ("Synonym of METICULOUS?", ["CARELESS", "PRECISE", "LAZY"], 1),
            ("Opposite of SCARCE?", ["RARE", "ABUNDANT", "LIMITED"], 1),
            ("Meaning of AMBIGUOUS?", ["UNCLEAR", "OBVIOUS", "SIMPLE"], 0),
            ("Synonym of DILIGENT?", ["HARDWORKING", "LAZY", "CARELESS"], 0),
            ("Opposite of HOSTILE?", ["FRIENDLY", "ANGRY", "UNFRIENDLY"], 0),
            ("Meaning of BENEVOLENT?", ["KIND", "CRUEL", "SELFISH"], 0),
            ("Synonym of ELATED?", ["VERY HAPPY", "SAD", "ANGRY"], 0),
            ("Opposite of ARROGANT?", ["PROUD", "HUMBLE", "RUDE"], 1),
            ("Meaning of OBSOLETE?", ["OUTDATED", "MODERN", "NEW"], 0),
            ("Synonym of VITAL?", ["ESSENTIAL", "USELESS", "OPTIONAL"], 0),
        ],

        "SPELLING": [
            ("Choose correct spelling", ["ACCOMMODATE", "ACOMMODATE", "ACCOMODATE"], 0),
            ("Choose correct spelling", ["PRIVILEGE", "PRIVILEDGE", "PRIVELEGE"], 0),
            ("Choose correct spelling", ["CONSCIENCE", "CONCIOUS", "CONSCIENSE"], 0),
            ("Choose correct spelling", ["QUESTIONNAIRE", "QUESTIONAIRE", "QUESTIONNARE"], 0),
            ("Choose correct spelling", ["ENVIRONMENT", "ENVIROMENT", "ENVIRNMENT"], 0),
            ("Choose correct spelling", ["DEFINITELY", "DEFINATELY", "DEFINETELY"], 0),

            ("Choose correct spelling", ["PRONUNCIATION", "PRONOUNCIATION", "PRONUNCIATON"], 0),
            ("Choose correct spelling", ["MISCELLANEOUS", "MISCELANEOUS", "MISCELLANEOUS"], 0),
            ("Choose correct spelling", ["ENTREPRENEUR", "ENTREPRENUER", "ENTREPRENEURR"], 0),
            ("Choose correct spelling", ["EMBARRASSMENT", "EMBARASSMENT", "EMBARRASMENT"], 0),
            ("Choose correct spelling", ["MAINTENANCE", "MAINTAINANCE", "MAINTENENCE"], 0),
            ("Choose correct spelling", ["CONVENIENCE", "CONVINENCE", "CONVENIANCE"], 0),
            ("Choose correct spelling", ["OCCASION", "OCASSION", "OCCATION"], 0),
            ("Choose correct spelling", ["EXAGGERATE", "EXAGERATE", "EXAGIRATE"], 0),
            ("Choose correct spelling", ["PERSEVERANCE", "PERSEVERENCE", "PERSERVERANCE"], 0),
            ("Choose correct spelling", ["ACKNOWLEDGE", "ACKNOWLEGE", "AKNOWLEDGE"], 0),
        ],

        "GRAMMAR": [
            ("If I ___ rich, I would travel.", ["AM", "WERE", "BE"], 1),
            ("She has ___ her homework.", ["DO", "DID", "DONE"], 2),
            ("Neither of them ___ present.", ["ARE", "IS", "WERE"], 1),
            ("He said that he ___ busy.", ["IS", "WAS", "ARE"], 1),
            ("Choose the correct passive voice.", [
                "A letter is written by him.",
                "A letter was written by him.",
                "A letter has written by him."
            ], 0),
            ("By next year, I ___ the course.", [
                "COMPLETE", "WILL HAVE COMPLETED", "COMPLETED"
            ], 1),

            ("If she had studied, she ___ passed.", ["WILL HAVE", "WOULD HAVE", "WOULD"], 1),
            ("The work ___ by tomorrow.", ["WILL COMPLETE", "WILL BE COMPLETED", "COMPLETED"], 1),
            ("He is senior ___ me.", ["THAN", "TO", "FROM"], 1),
            ("No sooner had he arrived ___ it started raining.", ["WHEN", "THAN", "THEN"], 1),
            ("Each of the boys ___ a prize.", ["HAVE", "HAS", "ARE"], 1),
            ("She speaks as if she ___ everything.", ["KNOWS", "KNEW", "KNOWN"], 1),
            ("The teacher asked me where I ___.", ["LIVE", "LIVED", "LIVING"], 1),
            ("Hardly had I reached ___ the bell rang.", ["WHEN", "THAN", "THEN"], 0),
            ("He is one of the best players who ___ here.", ["PLAY", "PLAYS", "PLAYING"], 0),
            ("I wish I ___ a bird.", ["AM", "WERE", "WAS"], 1),
        ],
    }
}

# ============================================================
# GAME VARIABLES
# ============================================================

player_count = 1
current_mode = "VOCABULARY"

scores = [0, 0, 0]
player_levels = [0, 0, 0]
level_progress = [0, 0, 0]

questions = [None, None, None]
used_questions = [{}, {}, {}]

feedback = ["", "", ""]
feedback_time = [0, 0, 0]

hover_start = [None, None, None]
hover_button = [None, None, None]

BUTTONS = []
MENU_BUTTONS = {}

game_state = "MENU"
fullscreen = False

# ============================================================
# HELPER FUNCTIONS
# ============================================================

def draw_text(text, font, color, x, y, center=True):
    surface = font.render(str(text), True, color)
    rect = surface.get_rect()

    if center:
        rect.center = (x, y)
    else:
        rect.topleft = (x, y)

    screen.blit(surface, rect)


def draw_fit_text(text, max_width, x, y, color=WHITE):
    size = 23

    while size > 13:
        current_font = pygame.font.SysFont("Arial", size, bold=True)

        if current_font.size(str(text))[0] <= max_width:
            break

        size -= 1

    draw_text(text, current_font, color, x, y)


def draw_wrapped(text, font, color, cx, y, max_width):
    words = text.split()
    lines = []
    line = ""

    for word in words:
        test = (line + " " + word).strip()

        if font.size(test)[0] <= max_width:
            line = test
        else:
            if line:
                lines.append(line)
            line = word

    if line:
        lines.append(line)

    line_height = font.get_height() + 6

    for line_text in lines:
        draw_text(line_text, font, color, cx, y)
        y += line_height


def draw_background():
    screen.blit(background, (0, 0))


def draw_button(rect, text, selected=False, color=CYAN):
    mouse = pygame.mouse.get_pos()
    hovered = rect.collidepoint(mouse)

    fill = BUTTON_HOVER if hovered else BUTTON

    if selected:
        fill = (67, 75, 125)

    pygame.draw.rect(screen, fill, rect, border_radius=14)

    pygame.draw.rect(
        screen,
        color if selected or hovered else MUTED,
        rect,
        3 if selected or hovered else 1,
        border_radius=14
    )

    draw_text(text, font_medium, WHITE, rect.centerx, rect.centery)


def reset_hover():
    for p in range(3):
        hover_start[p] = None
        hover_button[p] = None


# ============================================================
# QUESTION MANAGEMENT
# ============================================================

def get_level(player):
    return LEVELS[player_levels[player]]


def new_question(player):
    level = get_level(player)
    available = QUESTION_BANK[level][current_mode]

    key = (level, current_mode)

    if key not in used_questions[player]:
        used_questions[player][key] = set()

    used = used_questions[player][key]

    # Reset only after every question has been used
    if len(used) >= len(available):
        used.clear()

    remaining = [
        i for i in range(len(available))
        if i not in used
    ]

    index = random.choice(remaining)
    used.add(index)

    questions[player] = available[index]


def reset_game():
    for p in range(3):
        scores[p] = 0
        player_levels[p] = 0
        level_progress[p] = 0

        questions[p] = None
        used_questions[p].clear()

        feedback[p] = ""
        feedback_time[p] = 0

    reset_hover()

    for p in range(player_count):
        new_question(p)


def create_buttons():
    global BUTTONS

    BUTTONS = []
    lane_width = WIDTH // player_count

    for p in range(player_count):
        lane_x = p * lane_width

        button_width = lane_width - 50
        button_height = 65
        gap = 22

        buttons = []

        for i in range(3):
            rect = pygame.Rect(
                lane_x + 25,
                405 + i * (button_height + gap),
                button_width,
                button_height
            )
            buttons.append(rect)

        BUTTONS.append(buttons)


def start_game():
    global game_state

    reset_game()
    create_buttons()
    game_state = "PLAY"


# ============================================================
# AUTOMATIC LEVEL PROGRESSION
# ============================================================

def advance_player(player):
    level_progress[player] += 1

    if level_progress[player] >= QUESTIONS_PER_LEVEL:

        level_progress[player] = 0

        if player_levels[player] < len(LEVELS) - 1:
            player_levels[player] += 1

            new_level = get_level(player)
            feedback[player] = "LEVEL UP! " + new_level

        else:
            feedback[player] = "HARD LEVEL COMPLETE!"

    feedback_time[player] = pygame.time.get_ticks()


def submit_answer(player, answer_index):
    q = questions[player]

    if q is None:
        return

    now = pygame.time.get_ticks()

    if answer_index == q[2]:
        scores[player] += 10
        feedback[player] = "CORRECT! +10"
    else:
        scores[player] = max(0, scores[player] - 2)
        feedback[player] = "TRY AGAIN! -2"

    feedback_time[player] = now

    advance_player(player)
    new_question(player)

    hover_start[player] = None
    hover_button[player] = None


# ============================================================
# MAIN MENU
# ============================================================

def draw_menu():
    draw_background()

    draw_text(
        "ENGLISH PARADISE",
        font_title,
        CYAN,
        WIDTH // 2,
        105
    )

    draw_text(
        "THE HIND CLASSES",
        font_medium,
        ORANGE,
        WIDTH // 2,
        160
    )

    draw_text(
        "LEARN ENGLISH  |  PLAY  |  WIN",
        font_small,
        MUTED,
        WIDTH // 2,
        205
    )

    draw_text(
        "SELECT PLAYERS",
        font_large,
        WHITE,
        WIDTH // 2,
        285
    )

    MENU_BUTTONS["players"] = []

    for i, count in enumerate([1, 2, 3]):
        rect = pygame.Rect(350 + i * 200, 325, 170, 65)
        MENU_BUTTONS["players"].append(rect)

        label = "1 PLAYER" if count == 1 else f"{count} PLAYERS"

        draw_button(
            rect,
            label,
            player_count == count,
            PLAYER_COLORS[i]
        )

    draw_text(
        "SELECT CATEGORY",
        font_large,
        WHITE,
        WIDTH // 2,
        470
    )

    MENU_BUTTONS["modes"] = []

    for i, mode in enumerate(MODES):
        rect = pygame.Rect(155 + i * 250, 515, 220, 65)
        MENU_BUTTONS["modes"].append(rect)

        draw_button(
            rect,
            mode,
            current_mode == mode,
            CYAN
        )

    MENU_BUTTONS["start"] = pygame.Rect(490, 650, 300, 75)

    draw_button(
        MENU_BUTTONS["start"],
        "START GAME",
        True,
        ORANGE
    )

    draw_text(
        "LEVELS WILL INCREASE AUTOMATICALLY",
        font_small,
        YELLOW,
        WIDTH // 2,
        755
    )


def handle_menu_click(position):
    global player_count, current_mode

    for i, rect in enumerate(MENU_BUTTONS.get("players", [])):
        if rect.collidepoint(position):
            player_count = i + 1
            return

    for i, rect in enumerate(MENU_BUTTONS.get("modes", [])):
        if rect.collidepoint(position):
            current_mode = MODES[i]
            return

    start_rect = MENU_BUTTONS.get("start")

    if start_rect and start_rect.collidepoint(position):
        start_game()


# ============================================================
# GAME HEADER
# ============================================================

def draw_header():
    pygame.draw.rect(screen, PANEL, (0, 0, WIDTH, 115))

    pygame.draw.line(
        screen,
        CYAN,
        (0, 113),
        (WIDTH, 113),
        3
    )

    draw_text(
        "ENGLISH PARADISE",
        font_title,
        CYAN,
        WIDTH // 2,
        45
    )

    draw_text(
        "THE HIND CLASSES",
        font_small,
        ORANGE,
        WIDTH // 2,
        91
    )


# ============================================================
# PLAYER INTERFACE
# ============================================================

def draw_players():
    lane_width = WIDTH // player_count
    now = pygame.time.get_ticks()

    for p in range(player_count):
        lane_x = p * lane_width
        center_x = lane_x + lane_width // 2

        panel = pygame.Rect(
            lane_x + 8,
            125,
            lane_width - 16,
            595
        )

        pygame.draw.rect(screen, PANEL, panel, border_radius=18)

        pygame.draw.rect(
            screen,
            PLAYER_COLORS[p],
            panel,
            3,
            border_radius=18
        )

        draw_text(
            f"PLAYER {p + 1}",
            font_medium,
            PLAYER_COLORS[p],
            center_x,
            155
        )

        draw_text(
            f"SCORE: {scores[p]}",
            font_medium,
            ORANGE,
            center_x,
            195
        )

        level = get_level(p)

        draw_text(
            f"LEVEL: {level}",
            font_small,
            YELLOW,
            center_x,
            235
        )

        draw_text(
            f"PROGRESS: {level_progress[p]}/{QUESTIONS_PER_LEVEL}",
            font_small,
            MUTED,
            center_x,
            265
        )

        q = questions[p]

        if q is None:
            continue

        draw_wrapped(
            q[0],
            font_medium,
            WHITE,
            center_x,
            315,
            lane_width - 45
        )

        for i, answer in enumerate(q[1]):
            rect = BUTTONS[p][i]

            hovered = rect.collidepoint(pygame.mouse.get_pos())
            fill = BUTTON_HOVER if hovered else BUTTON

            pygame.draw.rect(
                screen,
                fill,
                rect,
                border_radius=13
            )

            pygame.draw.rect(
                screen,
                PLAYER_COLORS[p],
                rect,
                4 if hovered else 2,
                border_radius=13
            )

            draw_fit_text(
                answer,
                rect.width - 25,
                rect.centerx,
                rect.centery
            )

            # Hover progress bar
            if (
                hover_button[p] == i
                and hover_start[p] is not None
            ):
                elapsed = now - hover_start[p]
                progress = min(elapsed / HOVER_TIME, 1)

                bar_width = int(rect.width * progress)

                pygame.draw.rect(
                    screen,
                    ORANGE,
                    (
                        rect.x,
                        rect.bottom - 7,
                        bar_width,
                        7
                    ),
                    border_radius=4
                )

        # Feedback
        if feedback[p] and now - feedback_time[p] < 1600:

            if "CORRECT" in feedback[p]:
                color = GREEN
            elif "LEVEL UP" in feedback[p] or "COMPLETE" in feedback[p]:
                color = YELLOW
            else:
                color = RED

            draw_text(
                feedback[p],
                font_small,
                color,
                center_x,
                690
            )


# ============================================================
# MOUSE HOVER SYSTEM
# ============================================================

def handle_mouse_hover():
    now = pygame.time.get_ticks()
    mouse = pygame.mouse.get_pos()

    for p in range(player_count):

        selected_index = None

        for i, rect in enumerate(BUTTONS[p]):
            if rect.collidepoint(mouse):
                selected_index = i
                break

        if selected_index is None:
            hover_start[p] = None
            hover_button[p] = None
            continue

        if hover_button[p] != selected_index:
            hover_button[p] = selected_index
            hover_start[p] = now
            continue

        if (
            hover_start[p] is not None
            and now - hover_start[p] >= HOVER_TIME
        ):
            submit_answer(p, selected_index)


# ============================================================
# FOOTER
# ============================================================

def draw_footer():
    draw_text(
        f"CATEGORY: {current_mode}",
        font_small,
        CYAN,
        150,
        765
    )

    draw_text("M = MENU", font_small, WHITE, 420, 765)
    draw_text("R = RESET", font_small, WHITE, 570, 765)
    draw_text("F11 = FULLSCREEN", font_small, WHITE, 750, 765)
    draw_text("ESC = EXIT", font_small, WHITE, 1080, 765)


# ============================================================
# MAIN LOOP
# ============================================================

running = True

while running:

    clock.tick(FPS)

    for event in pygame.event.get():

        if event.type == pygame.QUIT:
            running = False

        elif event.type == pygame.KEYDOWN:

            if event.key == pygame.K_ESCAPE:
                running = False

            elif event.key == pygame.K_F11:
                fullscreen = not fullscreen

                if fullscreen:
                    screen = pygame.display.set_mode(
                        (WIDTH, HEIGHT),
                        pygame.SCALED | pygame.FULLSCREEN
                    )
                else:
                    screen = pygame.display.set_mode(
                        (WIDTH, HEIGHT),
                        pygame.SCALED
                    )

            elif game_state == "PLAY":

                if event.key == pygame.K_m:
                    game_state = "MENU"
                    reset_hover()

                elif event.key == pygame.K_r:
                    reset_game()

        elif event.type == pygame.MOUSEBUTTONDOWN:

            if event.button == 1 and game_state == "MENU":
                handle_menu_click(event.pos)

    # Draw screen
    if game_state == "MENU":
        draw_menu()

    elif game_state == "PLAY":
        draw_background()
        draw_header()
        draw_players()
        draw_footer()
        handle_mouse_hover()

    pygame.display.flip()


# ============================================================
# EXIT
# ============================================================

pygame.quit()
sys.exit()
