"""Configuração do jogo: locais, itens, dificuldades, horários, regras numéricas e textos de ajuda.

Tudo o que ajusta o equilíbrio do jogo fica aqui, separado da lógica (game.py e mixins).
"""

from pathlib import Path

import pygame


# Coordenadas em pixels do mapa (80 x 60 tiles de 32 px).
# "position" é o ponto de interação (porta) de cada local; o raio de interação é de 92 px.
ZONES = [
    {"id": "shop", "name": "LOJA", "position": (1300, 1500), "color": (243, 190, 76)},
    {"id": "bar", "name": "BARZINHO", "position": (500, 1300), "color": (229, 119, 76)},
    {"id": "fair", "name": "FEIRA MUSICAL", "position": (1950, 860), "color": (99, 196, 131)},
    {"id": "concert", "name": "CASA DE SHOWS", "position": (500, 550), "color": (181, 132, 230)},
    {"id": "home", "name": "SUA CASA", "position": (650, 1800), "color": (104, 185, 224)},
    {"id": "station", "name": "ESTAÇÃO", "position": (1950, 400), "color": (226, 217, 119)},
]

ITEMS = {
    "chapeu": {"name": "Chapéu", "price": 100, "kind": "roupa"},
    "sapatos": {"name": "Sapatos sociais", "price": 150, "kind": "roupa"},
    "calca": {"name": "Calça social", "price": 200, "kind": "roupa"},
    "blazer": {"name": "Blazer", "price": 300, "kind": "roupa"},
    "fusca": {"name": "Fusca usado", "price": 900, "kind": "veiculo"},
    "passagem": {"name": "Passagem de trem", "price": 2400, "kind": "passagem"},
}
# Revólver: o dobro da passagem. Fica equipado e permite derrubar o agiota numa caçada.
ITEMS["arma"] = {"name": "Revólver", "price": 2 * ITEMS["passagem"]["price"], "kind": "arma"}


def new_stats():
    """Estatísticas da partida mostradas no fim e guardadas no ranking."""
    return {"days": 1, "shows": 0, "earned": 0, "best_accuracy": 0.0, "best_combo": 0, "best_bonus": "",
            "best_bonus_mult": 0.0, "payments": 0, "paid_total": 0, "chases": 0, "escapes": 0, "traps": 0,
            "robberies": 0, "shots": 0, "hits": 0, "capangas": 0, "agiota": 0, "muggers": 0, "cheat": 0}

CLOTHING_KEYS = ["chapeu", "sapatos", "calca", "blazer"]
# "level"/"multiplier" afetam o minigame de ritmo (dificuldade do beatmap e
# recompensa). As demais chaves afetam o resto do jogo, conforme pedido no
# enunciado: velocidade (player_speed_mult, agiota_speed), quantidade de
# obstáculos (npc_count) e tempo limite (chase_window, na fuga do agiota).
DIFFICULTIES = {
    "Fácil": {
        "level": 0, "multiplier": 0.85,
        "player_speed_mult": 1.05, "npc_count": 6,
        "agiota_speed": 120, "chase_window": 24.0, "muggers": 2, "mugger_speed": 120, "trap_interval": 2.6,
    },
    "Normal": {
        "level": 1, "multiplier": 1.0,
        "player_speed_mult": 1.0, "npc_count": 9,
        "agiota_speed": 148, "chase_window": 20.0, "muggers": 3, "mugger_speed": 140, "trap_interval": 2.0,
    },
    "Difícil": {
        "level": 2, "multiplier": 1.25,
        "player_speed_mult": 0.97, "npc_count": 13,
        "agiota_speed": 172, "chase_window": 16.0, "muggers": 4, "mugger_speed": 160, "trap_interval": 1.6,
    },
}
DAY_START, DAY_END = 8 * 60, 27 * 60  # o dia vai das 08:00 às 03:00 da madrugada
LATE_HOUR = 22 * 60                      # a partir daqui o jogo lembra de ir dormir
REST_BEFORE = 24 * 60                    # dormir antes da meia-noite deixa o próximo dia "descansado"
CALIBRATION_BEATS, CALIBRATION_INTERVAL, CALIBRATION_LEAD = 14, 0.5, 1.2
SETTINGS_ROWS = ("volume", "sfx_volume", "approach", "audio_offset", "calibrate", "keys", "keys_reset", "back")
ORANGE_TEXT = (255, 176, 102)
# Teclas que não podem virar tecla de pista (têm função fixa no jogo).
RESERVED_KEYS = (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_F2)
# Volume do som ambiente por tela (0 = mudo; durante o show só toca a música).
AMBIENT_BY_STATE = {
    "menu": 0.5, "help": 0.4, "ranking": 0.4, "end_name": 0.3, "playing": 1.0, "shop": 0.5,
    "sleep_confirm": 0.5, "chase": 1.0, "paused": 0.3, "venue_info": 0.5,
    "rhythm_result": 0.0, "rhythm": 0.0, "settings": 0.3, "calibrate": 0.0, "rebind": 0.3,
}
HENCHMEN_PER_MISS = 2      # cada cobrança perdida depois da primeira traz mais 2 capangas
NIGHT_DANGER = 22 * 60     # a partir daqui assaltantes rondam a cidade
ROBBERY_SHARE = 0.4        # parte do dinheiro levada num assalto
ROBBERY_CLOTHES_CHANCE = 0.5  # chance de o assaltante levar também uma peça de roupa
REPEAT_PENALTY = 0.2       # cada show repetido no mesmo local, no mesmo dia, paga 20% menos...
REPEAT_FLOOR = 0.5         # ...até no mínimo metade do cachê
# Zoom da câmera: o mundo é desenhado numa área menor (800 x 450) e ampliado para a
# janela de 1280 x 720. O HUD, os letreiros e as setas são desenhados depois, já na
# resolução cheia, para o texto continuar nítido.
VIEW_SIZE = (800, 450)
PLAYER_SPEED = 225  # px/s a pé (era 300; a câmera mais próxima pede um ritmo mais calmo)
# Código secreto: digitar G R A N A durante o jogo liga/desliga o dinheiro ilimitado.
CHEAT_CODE = "grana"
CHEAT_MONEY = 999_999
START_MONEY = 0  # começa sem nada: o primeiro cachê (Barzinho, a partir das 12h) paga a 1ª cobrança (dia 2)
MUSIC_DIR = Path(__file__).resolve().parent / "assets" / "music"
# Cada local tem a sua música (beatmap JSON). Na fase 2 (feira e casa de shows)
# entra a "energia da plateia": se ela zerar, a apresentação termina sem pagamento.
VENUES = {
    "bar": {"name": "Barzinho", "reward": 280, "level": 0, "required": 0, "phase": 1,
            "song": "musica1.json", "song_title": "Música 1", "crowd": False, "hours": (12, 27),
            "blurb": "Um barzinho acolhedor: a plateia perdoa alguns erros.",
            "rule": "Fase 1 - acerte as notas para ganhar cachê. Sem pressão da plateia."},
    "fair": {"name": "Feira musical", "reward": 520, "level": 1, "required": 1, "phase": 2,
             "song": "musica2.json", "song_title": "Música 2", "crowd": True, "hours": (8, 18),
             "blurb": "A feira está cheia e a plateia exigente. Vista-se bem!",
             "rule": "Fase 2 - a plateia perde energia quando você erra. Se zerar, acabou o show."},
    "concert": {"name": "Casa de shows", "reward": 850, "level": 2, "required": 3, "phase": 2,
                "song": "cidade_em_pulso.json", "song_title": "Cidade em Pulso", "crowd": True, "hours": (19, 27),
                "blurb": "O palco principal da cidade: cachê alto, plateia implacável.",
                "rule": "Fase 2 - a plateia perde energia quando você erra. Se zerar, acabou o show."},
}
DIFFICULTY_TEXT = {
    "Fácil": "Notas espaçadas, agiota lento, 24 s de fuga e 2 assaltantes à noite.",
    "Normal": "Equilibrado: agiota médio, 20 s de fuga e 3 assaltantes à noite.",
    "Difícil": "Mais notas, agiota rápido, só 16 s de fuga e 4 assaltantes à noite.",
}
HELP_LINES = (
    ("Objetivo", "Pague a cobrança diária do agiota tocando nos palcos da cidade."),
    ("Teclas", "WASD/setas: andar.  E: interagir e Fusca.  B: pagar.  F: atirar.  I: inventário.  ESC: pausa"),
    ("Ritmo", "Pistas D F J K (mude em Ajustes). Combos dão 2X-4X; chegar perto do perfeito dá até x4."),
    ("Horários", "Feira 08h-18h, Barzinho 12h-03h, Casa de shows 19h-03h. Repetir o local no dia paga menos."),
    ("Noite", "Depois das 22h assaltantes rondam a cidade: a pé, você perde 40% do dinheiro e talvez uma roupa."),
    ("Dormir", "Durma em casa antes das 03:00 (antes da meia-noite = dia seguinte descansado)."),
    ("Loja", "A Feira pede 1 peça de roupa e a Casa de shows pede 3. O Fusca anda rápido (25% mais lento na grama)."),
    ("Cobrança", "Pague com B (ou no HUD) antes de dormir. Quem não paga é caçado (+2 capangas a cada falta)."),
    ("Revólver", "Na loja por R$ 4.800. F atira para onde você olha; o clique atira no cursor."),
    ("Derrota", "Ser pego encerra o jogo. Na caçada eles largam armadilhas: pisar numa prende por 1 s."),
    ("Vitória", "Fuja de trem com a passagem, ou derrube o agiota numa caçada e durma em casa."),
)
