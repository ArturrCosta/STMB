"""Classe principal do jogo: estados, eventos, menus, minigame de ritmo, ajustes, save e fim de jogo.

A classe `Game` é montada a partir de partes com responsabilidades separadas:

* `CityMixin`  (game_city.py)  - exploração da cidade, Fusca, assaltantes, loja, cobrança e dias;
* `ChaseMixin` (game_chase.py) - caçada do agiota/capangas, armadilhas e revólver;
* `ViewMixin`  (game_view.py)  - desenho de todas as telas;
* constantes e regras numéricas em config.py.
"""

import logging
import math
import random
import time

import pygame

import savegame
import ui
from audio import AudioManager
from camera import Camera
from car import Car
from config import (AMBIENT_BY_STATE, CALIBRATION_BEATS, CALIBRATION_INTERVAL, CALIBRATION_LEAD, CHEAT_MONEY,
                    DIFFICULTIES, ITEMS, MUSIC_DIR, PLAYER_SPEED, REPEAT_FLOOR, REPEAT_PENALTY, RESERVED_KEYS,
                    SETTINGS_ROWS, START_MONEY, VENUES, VIEW_SIZE, new_stats)
from config import HENCHMEN_PER_MISS, ZONES  # noqa: F401  (reexportadas para "from game import ...")
from game_chase import ChaseMixin
from game_city import CityMixin
from game_view import ViewMixin
from navigation import NavGrid
from player import Player
from ranking import Ranking
from rhythm import (DEFAULT_LANE_KEYS, RhythmSession, lane_key_codes, load_beatmap, load_settings, reward_for,
                    save_settings)
from tiled_map import TiledMap


class Game(CityMixin, ChaseMixin, ViewMixin):
    """Controla os estados, regras, interface e progressão do jogo."""

    def __init__(self):
        try:
            self.tiled_map = TiledMap("assets/maps/cidade.tmx")
            self.player = Player()
        except (OSError, ValueError, pygame.error) as error:
            logging.error("Falha ao carregar assets do jogo (mapa ou sprite do jogador): %s", error)
            raise
        self.player.reset_position((1280, 900))
        self.camera = Camera(
            VIEW_SIZE[0],
            VIEW_SIZE[1],
            self.tiled_map.width,
            self.tiled_map.height,
        )
        self.ranking = Ranking()
        self.audio = AudioManager()
        self.buttons = []  # áreas clicáveis da tela atual: (retângulo, ação)
        self.clock_fn = time.perf_counter
        self.shows_today = {}  # local -> quantos shows já fez hoje
        self.rested_day = False
        self.reminders = set()
        self.muggers = []
        self.car = None
        self.driving = False
        self.popups = []      # textos grandes animados no show ("2X", "COMBO 50!")
        self.sparks = []      # partículas dos efeitos
        self.world_sparks = []  # partículas no mapa (armadilha fechando)
        self._world = None      # superfície do mundo antes do zoom
        self.toast_kind = "info"
        self.toast_total = 0.0
        self.settings_index = 0
        self.calibration = None
        self.rebind = None
        self.mouse_pos = (-1, -1)
        self.venue_info = None
        self.nav = NavGrid(
            self.tiled_map.solid_rects, self.tiled_map.width, self.tiled_map.height,
            ground=self.tiled_map.is_ground_cell,
        )

        pygame.font.init()
        self.font_title = ui.load_font("Bold", 40)
        self.font_large = ui.load_font("Bold", 26)
        self.font = ui.load_font("Medium", 19)
        self.font_small = ui.load_font("Medium", 15)
        self.font_tiny = ui.load_font("Medium", 13)
        self.font_big_number = ui.load_font("Bold", 30)
        self.font_label = ui.load_font("Bold", 12)
        self.font_huge = ui.load_font("Bold", 110)
        self.font_combo = ui.load_font("Bold", 52)

        self.state = "menu"
        self.menu_index = 0
        self.difficulty_names = list(DIFFICULTIES.keys())
        self.difficulty_index = 1
        self.difficulty = "Normal"
        self.has_save = savegame.has_save()
        self.menu_options = self._build_menu()
        self.paused_from = "playing"
        self.ranking_filter = None  # None = todas as dificuldades
        self.ranking_index = 0      # linha selecionada no ranking (detalhes embaixo)
        self.last_rank_id = None    # partida recém-salva (destacada no ranking)
        self.last_rank_position = None
        self.victory_bonus = 0
        self.selected_zone = None
        self.shop_index = 0
        self.shop_stock = []
        self.inventory = []
        self.money = 0
        self.debt = 1000
        self.daily_payment = 200
        self.day = 1
        self.phase = 1
        self.clock_minutes = 8 * 60
        self.score = 0
        self.songs_performed = 0
        self.tired_day = False
        self.toast_text = ""
        self.toast_timer = 0.0
        self.end_result = None
        self.end_reason = ""
        self.result_saved = False
        self.player_name = ""
        self.rank_return_state = "menu"

        # Estado temporário das apresentações.
        self.active_venue = None
        self.rhythm = None
        self.rhythm_settings = load_settings()
        self.audio.set_volume(self.rhythm_settings["sfx_volume"] / 100)
        self.rhythm_result = None
        self.rhythm_target_y = 515
        self.rhythm_lanes = [490, 590, 690, 790]

        # NPCs que caminham pela cidade e o agiota que persegue o jogador
        # quando uma cobrança não é paga.
        self.npcs = []
        self.hunters = []  # agiota + capangas durante a caçada
        self.traps = []    # armadilhas que eles largam pelo caminho
        self.stun_label = "ATORDOADO"
        self._reset_run_extras()
        self.missed_payments = 0
        self.chase_timer = 0.0
        self.chase_window = 0.0

        self._refresh_shop_stock()

    # ------------------------------------------------------------------
    # Eventos e atualização
    # ------------------------------------------------------------------
    def handle_event(self, event):
        if self.state == "rhythm" and event.type in (pygame.KEYDOWN, pygame.KEYUP):
            self._handle_rhythm_key(event)
            return
        if self.state == "calibrate" and event.type == pygame.KEYDOWN:
            self._handle_calibration_key(event.key)
            return
        if self.state == "rebind" and event.type == pygame.KEYDOWN:
            self._handle_rebind_key(event.key)
            return
        if event.type == pygame.MOUSEMOTION:
            self.mouse_pos = event.pos  # já em coordenadas do jogo (convertido em main.py)
            return
        if event.type == pygame.MOUSEBUTTONDOWN:
            if getattr(event, "button", 1) == 1:
                for rect, action in self.buttons:
                    if rect.collidepoint(event.pos):
                        action()
                        break
                else:
                    if self.state in ("playing", "chase") and self._armed():
                        self._shoot(self._to_world(event.pos))
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F2:
            muted = self.audio.toggle_mute()
            self._set_toast("Som desligado (F2 liga de novo)." if muted else "Som ligado.")
            return
        focus_lost = getattr(pygame, "WINDOWFOCUSLOST", None)
        if focus_lost is not None and event.type == focus_lost and self.state in ("playing", "chase"):
            self._pause()  # tirar o foco da janela pausa o jogo
            return
        if event.type != pygame.KEYDOWN:
            return

        if self.state in ("playing", "shop"):
            self._cheat_input(event)

        if self.state == "menu":
            self._handle_menu(event.key)
        elif self.state == "help":
            if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE):
                self.audio.play("ui_back")
                self.state = "menu"
        elif self.state == "settings":
            self._handle_settings(event.key)
        elif self.state == "playing":
            self._handle_playing(event.key)
        elif self.state == "chase":
            if event.key in (pygame.K_ESCAPE, pygame.K_p):
                self._pause()
            elif event.key == pygame.K_f:
                self._shoot()
            elif event.key == pygame.K_b:
                self._pay_now()
        elif self.state == "shop":
            self._handle_shop(event.key)
        elif self.state == "sleep_confirm":
            if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self._confirm_sleep()
            elif event.key == pygame.K_b:
                self._pay_now()
            elif event.key in (pygame.K_ESCAPE, pygame.K_e):
                self._cancel_sleep()
        elif self.state == "venue_info":
            if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_e):
                self._confirm_venue()
            elif event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE, pygame.K_q):
                self._cancel_venue()
        elif self.state == "rhythm_result":
            if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE):
                self.audio.play("ui_confirm")
                self._leave_rhythm_result()
        elif self.state == "paused":
            if event.key in (pygame.K_RETURN, pygame.K_ESCAPE, pygame.K_p):
                self.state = self.paused_from
            elif event.key == pygame.K_m:
                self._back_to_menu()
        elif self.state == "ranking":
            if event.key in (pygame.K_LEFT, pygame.K_a):
                self._cycle_ranking_filter(-1)
            elif event.key in (pygame.K_RIGHT, pygame.K_d):
                self._cycle_ranking_filter(1)
            elif event.key in (pygame.K_UP, pygame.K_w):
                self.ranking_index = max(0, self.ranking_index - 1)
                self.audio.play("ui_move")
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.ranking_index = min(9, self.ranking_index + 1)
                self.audio.play("ui_move")
            elif event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_m):
                self.state = self.rank_return_state
        elif self.state == "end_name":
            self._handle_name_entry(event)

    def _update_ambient(self, dt):
        """Dia/noite e volume do som ambiente conforme o relógio do jogo e a tela atual."""
        level = AMBIENT_BY_STATE.get(self.state, 0.0)
        hour = (self.clock_minutes / 60) % 24
        if 7 <= hour < 18:
            night = 0.0
        elif 18 <= hour < 20:
            night = (hour - 18) / 2
        elif hour >= 20 or hour < 5:
            night = 1.0
        else:  # 5h-7h: amanhecendo
            night = (7 - hour) / 2
        self.audio.set_ambient(level * (1 - night), level * night)
        self.audio.update(dt)

    def update(self, dt):
        if self.toast_timer > 0:
            self.toast_timer = max(0, self.toast_timer - dt)
        self._update_ambient(dt)

        # O tempo avança enquanto o jogador está no mundo ou em uma atividade.
        if self.state in ("playing", "shop", "rhythm", "chase"):
            self.clock_minutes += dt * 6
            # Se o relógio chegar às 03:00 durante uma música/QTE/perseguição,
            # deixa a atividade terminar e só então inicia o próximo dia.
            if self.clock_minutes >= 27 * 60 and self.state not in ("rhythm", "chase"):
                self._advance_day(slept=False, forced=True)

        if self.cheat_money:
            self.money = max(self.money, CHEAT_MONEY)

        if self.state == "calibrate":
            self._update_calibration()

        if self.state == "playing":
            self._update_reminders()
            self._update_npcs(dt)
            self._move_player(dt)
            self._update_muggers(dt)
            self._update_combat(dt)

        elif self.state == "rhythm":
            self._update_rhythm(dt)


        elif self.state == "chase":
            self._update_chase(dt)

    # ------------------------------------------------------------------
    # Menus
    # ------------------------------------------------------------------
    def _build_menu(self):
        options = ["Continuar"] if self.has_save else []
        options += ["Novo jogo", "Dificuldade", "Ranking", "Como jogar", "Ajustes", "Sair"]
        return options

    def _pause(self):
        self.paused_from = self.state
        self.state = "paused"

    def _back_to_menu(self):
        if self.paused_from == "playing":
            self._autosave()
        self.hunters = []
        self.traps = []
        self.has_save = savegame.has_save()
        self.menu_options = self._build_menu()
        self.menu_index = 0
        self.state = "menu"

    def _cycle_ranking_filter(self, step):
        options = [None] + self.difficulty_names
        index = options.index(self.ranking_filter)
        self.ranking_filter = options[(index + step) % len(options)]
        self.ranking_index = 0
        self.audio.play("ui_move")

    def _set_difficulty(self, step):
        self.difficulty_index = (self.difficulty_index + step) % len(self.difficulty_names)
        self.difficulty = self.difficulty_names[self.difficulty_index]
        self.audio.play("ui_move")

    def _handle_menu(self, key):
        if key in (pygame.K_UP, pygame.K_w):
            self.menu_index = (self.menu_index - 1) % len(self.menu_options)
            self.audio.play("ui_move")
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.menu_index = (self.menu_index + 1) % len(self.menu_options)
            self.audio.play("ui_move")
        elif key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_KP1, pygame.K_KP2, pygame.K_KP3):
            numbers = {pygame.K_1: 0, pygame.K_KP1: 0, pygame.K_2: 1, pygame.K_KP2: 1, pygame.K_3: 2, pygame.K_KP3: 2}
            self.difficulty_index = numbers[key]
            self.difficulty = self.difficulty_names[self.difficulty_index]
        elif key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
            if self.menu_options[self.menu_index] == "Dificuldade":
                self._set_difficulty(-1 if key in (pygame.K_LEFT, pygame.K_a) else 1)
        elif key in (pygame.K_RETURN, pygame.K_SPACE):
            self._activate_menu_option()
        elif key == pygame.K_ESCAPE:
            pygame.event.post(pygame.event.Event(pygame.QUIT))

    def _activate_menu_option(self):
        self.audio.play("ui_confirm")
        choice = self.menu_options[self.menu_index]
        if choice == "Continuar":
            self._load_saved_game()
        elif choice == "Novo jogo":
            self._start_new_game()
        elif choice == "Dificuldade":
            self._set_difficulty(1)
        elif choice == "Ranking":
            self.end_result = None
            self.result_saved = False
            self.ranking_index = 0
            self.rank_return_state = "menu"
            self.state = "ranking"
        elif choice == "Como jogar":
            self.state = "help"
        elif choice == "Ajustes":
            self.settings_index = 0
            self.state = "settings"
        else:
            pygame.event.post(pygame.event.Event(pygame.QUIT))

    def _click_menu_option(self, index):
        self.menu_index = index
        self._activate_menu_option()

    def _reset_run_extras(self):
        """Estado da partida ligado à cobrança, à arma e às estatísticas do placar."""
        self.paid_next = False      # cobrança da manhã seguinte já paga (botão B)
        self.agiota_dead = False    # derrubado a tiros: sem cobranças; dormir encerra com vitória
        self.fleeing = []           # capangas fugindo depois que o agiota cai
        self.bullets = []
        self.fallen = []            # quem levou tiro (cai e some aos poucos)
        self.shot_cooldown = 0.0
        self.aim = pygame.Vector2(0, 1)
        self.end_ending = None
        self.banner = None          # letreiro grande no meio da tela ("AGIOTA DERRUBADO!")
        self.stats = new_stats()
        self.cheat_money = False
        self.cheat_buffer = ""
        self.money_before_cheat = 0

    def _start_new_game(self, announce=True):
        self.player = Player()
        self.player.reset_position((1280, 900))
        self.player.base_speed = round(PLAYER_SPEED * DIFFICULTIES[self.difficulty]["player_speed_mult"])
        self.inventory = []
        self.money = START_MONEY
        self.debt = 1000
        self.daily_payment = 200
        self.day = 1
        self.phase = 1
        self.clock_minutes = 8 * 60
        self.score = 0
        self.songs_performed = 0
        self.tired_day = False
        self.end_result = None
        self.end_reason = ""
        self.result_saved = False
        self.active_venue = None
        self.rhythm = None
        self.rhythm_result = None
        self.missed_payments = 0
        self.hunters = []
        self.traps = []
        self._reset_run_extras()
        self.muggers = []
        self.car = None
        self.driving = False
        self.chase_timer = 0.0
        self.chase_window = 0.0
        self.victory_bonus = 0
        self.paused_from = "playing"
        self.shows_today = {}
        self.rested_day = False
        self.reminders = set()
        self._spawn_npcs()
        self._refresh_shop_stock()
        self.camera.update(self.player)

        # Começa sem dinheiro: o agiota dá o primeiro dia de prazo e cobra na manhã seguinte.
        logging.info("Nova partida. Dificuldade=%s; dinheiro inicial=%s", self.difficulty, self.money)
        self.state = "playing"
        if announce:
            self._set_toast(f"Dia 1: bolso vazio e dívida de {ui.money(self.debt)}. O Barzinho abre às 12h; "
                            f"a primeira cobrança vem amanhã cedo.", seconds=6)

    # ------------------------------------------------------------------
    # Minigame de ritmo
    # ------------------------------------------------------------------
    def _load_venue_info(self, venue_id):
        """Dados mostrados na tela do local. Já valida música e fase para avisar antes de entrar."""
        venue = VENUES[venue_id]
        level = DIFFICULTIES[self.difficulty]["level"] + venue["level"]
        info = {"ok": False, "error": "", "level": level + 1, "song": venue["song_title"],
                "max_reward": round(reward_for(1.0, venue["reward"], DIFFICULTIES[self.difficulty]["multiplier"])
                                    * self._pay_factor(venue_id))}
        try:
            beatmap = load_beatmap(MUSIC_DIR / venue["song"], level)
        except Exception as error:  # qualquer falha vira aviso na tela e registro em error.log
            logging.exception("Música de %s indisponível", venue["name"])
            info["error"] = f"{type(error).__name__}: {error}"
            return info
        info.update(ok=True, duration=beatmap["duration"], bpm=beatmap["bpm"], notes=len(beatmap["notes"]))
        return info

    def _pay_factor(self, venue_id):
        """Cachê cai 20% a cada repetição do mesmo local no mesmo dia (mínimo 50%)."""
        return max(REPEAT_FLOOR, 1.0 - REPEAT_PENALTY * self.shows_today.get(venue_id, 0))

    def _venue_status(self, venue_id):
        """(pode tocar agora?, texto curto, cor) conforme o horário de funcionamento."""
        venue = VENUES[venue_id]
        opens, closes = venue["hours"]
        if not opens * 60 <= self.clock_minutes < closes * 60:
            if self.clock_minutes < opens * 60:
                return False, f"Fechado - abre às {opens:02d}:00", ui.MUTED
            return False, "Fechado por hoje", ui.MUTED
        factor = self._pay_factor(venue_id)
        if factor < 1:
            return True, f"Aberto até {closes % 24:02d}:00 - cachê {round(factor * 100)}%", ui.GOLD
        return True, f"Aberto até {closes % 24:02d}:00", ui.GREEN

    def _confirm_venue(self):
        if self.venue_info is None or not self.venue_info["ok"]:
            self.audio.play("error")
            return
        available, reason, _ = self._venue_status(self.active_venue)
        if not available:
            self.audio.play("error")
            self._set_toast(f"{VENUES[self.active_venue]['name']}: {reason.lower()}.", kind="warn")
            self.active_venue = None
            self.state = "playing"
            return
        self.phase = max(self.phase, VENUES[self.active_venue]["phase"])
        self.audio.play("stage_start")
        self._start_rhythm(self.active_venue)

    def _cancel_venue(self):
        self.audio.play("ui_back")
        self.active_venue = None
        self.venue_info = None
        self.state = "playing"

    def _start_rhythm(self, venue_id):
        self.rhythm_result = None
        venue = VENUES[venue_id]
        level = DIFFICULTIES[self.difficulty]["level"] + venue["level"]
        try:
            beatmap = load_beatmap(MUSIC_DIR / venue["song"], level)
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.music.load(str(beatmap["audio"]))
            pygame.mixer.music.set_volume(self.rhythm_settings["volume"] / 100)
            self.rhythm = RhythmSession(beatmap, self.rhythm_settings.copy(), crowd_meter=venue["crowd"])
            pygame.mixer.music.play()
            self.rhythm.start()
        except Exception as error:  # música, mixer ou beatmap: registra tudo e volta ao mapa
            logging.exception("Falha ao iniciar apresentação em %s", venue["name"])
            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
            self.rhythm = None
            self.active_venue = None
            self.state = "playing"
            self._set_toast(f"Não foi possível iniciar a música ({type(error).__name__}). Veja logs/error.log.", seconds=5)
            return
        self.state = "rhythm"
        logging.info("Começou apresentação em %s (%s), nível %s", venue["name"], venue["song"], level)

    def _update_rhythm(self, dt):
        position = pygame.mixer.music.get_pos() if hasattr(pygame.mixer.music, "get_pos") else -1
        if position and position > 0:
            self.rhythm.sync_to_audio(position / 1000)
        self.rhythm.update()
        self._collect_rhythm_events()
        self._update_effects(dt)
        if not pygame.mixer.music.get_busy() and self.rhythm.song_time() < self.rhythm.map["duration"] - 1.0:
            self._abandon_rhythm("Reprodução interrompida. Sem pagamento.")
        elif self.rhythm.failed:
            self._finish_rhythm(failed=True)
        elif self.rhythm.finished:
            self._finish_rhythm()

    def _handle_rhythm_key(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self._abandon_rhythm("Apresentação abandonada: sem pagamento.")
            return
        lane = self.lane_codes.index(event.key) if event.key in self.lane_codes else None
        if lane is not None:
            if event.type == pygame.KEYDOWN:
                self.rhythm.key_down(lane)
            else:
                self.rhythm.key_up(lane)

    def _abandon_rhythm(self, message):
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
        self.rhythm = None
        self.active_venue = None
        self.state = "playing"
        self._set_toast(message)

    def _finish_rhythm(self, failed=False):
        pygame.mixer.music.stop()
        venue = VENUES[self.active_venue]
        accuracy = self.rhythm.accuracy
        bonus = None if failed else self.rhythm.bonus()
        factor = self._pay_factor(self.active_venue)
        if failed:  # a plateia vaiou: sem cachê e sem pontos de bônus
            reward, lost_item = 0, None
        else:
            reward = reward_for(accuracy, venue["reward"], DIFFICULTIES[self.difficulty]["multiplier"])
            reward = round(reward * factor * (bonus[1] if bonus else 1.0))
            lost_item = self._lose_random_item() if accuracy < 0.65 else None
            self.score += self.rhythm.score // 10
            self.score += reward // 10
        self.money += reward
        self.shows_today[self.active_venue] = self.shows_today.get(self.active_venue, 0) + 1
        if not failed:
            stats = self.stats
            stats["shows"] += 1
            stats["earned"] += reward
            stats["best_accuracy"] = max(stats["best_accuracy"], round(accuracy, 4))
            stats["best_combo"] = max(stats["best_combo"], self.rhythm.max_combo)
            if bonus and bonus[1] > stats["best_bonus_mult"]:
                stats["best_bonus"], stats["best_bonus_mult"] = bonus[0], bonus[1]
        self.audio.play("boo" if failed else "cash" if reward > 0 else "error")
        self.songs_performed += 1
        self.rhythm_result = {"venue": venue["name"], "song": venue["song_title"], "accuracy": accuracy,
                              "score": self.rhythm.score, "combo": self.rhythm.max_combo,
                              "counts": self.rhythm.counts.copy(), "reward": reward,
                              "failed": failed, "crowd": self.rhythm.crowd, "bonus": bonus,
                              "factor": factor,
                              "lost_item": ITEMS[lost_item]["name"] if lost_item else None}
        logging.info(
            "Apresentação %s (%s): precisão=%.2f%%; pontos=%s; pagamento=%s%s",
            venue["name"], venue["song_title"], accuracy * 100, self.rhythm.score, reward,
            "; plateia vaiou" if failed else "",
        )
        self.active_venue = None
        self.rhythm = None
        self.state = "rhythm_result"

    def _leave_rhythm_result(self):
        self.state = "playing"
        self._autosave()

    def _lose_random_item(self):
        """Apresentação ruim: perde uma peça de roupa (Fusca e passagem não se perdem)."""
        clothes = [item for item in self.inventory if ITEMS[item]["kind"] == "roupa"]
        if not clothes:
            return None
        item_key = random.choice(clothes)
        self.inventory.remove(item_key)
        logging.info("Item perdido: %s", item_key)
        return item_key

    # ------------------------------------------------------------------
    # Ajustes e calibração da sincronia
    # ------------------------------------------------------------------
    def _handle_settings(self, key):
        row = SETTINGS_ROWS[self.settings_index]
        if key in (pygame.K_UP, pygame.K_w):
            self.settings_index = (self.settings_index - 1) % len(SETTINGS_ROWS)
            self.audio.play("ui_move")
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.settings_index = (self.settings_index + 1) % len(SETTINGS_ROWS)
            self.audio.play("ui_move")
        elif key in (pygame.K_LEFT, pygame.K_a):
            self._change_setting(row, -1)
        elif key in (pygame.K_RIGHT, pygame.K_d):
            self._change_setting(row, 1)
        elif key in (pygame.K_RETURN, pygame.K_SPACE):
            if row == "calibrate":
                self._start_calibration()
            elif row == "keys":
                self._start_rebind()
            elif row == "keys_reset":
                self._set_lane_keys(DEFAULT_LANE_KEYS)
                self.audio.play("ui_confirm")
                self._set_toast("Teclas do ritmo: " + " ".join(self.lane_labels))
            elif row == "back":
                self._leave_settings()
            else:
                self._change_setting(row, 1)
        elif key == pygame.K_ESCAPE:
            self._leave_settings()

    def _change_setting(self, row, direction):
        settings = self.rhythm_settings
        if row in ("volume", "sfx_volume"):
            settings[row] = max(0, min(100, settings[row] + 10 * direction))
        elif row == "approach":  # para a direita = notas mais rápidas (menos tempo na tela)
            settings[row] = round(max(1.0, min(3.0, settings[row] - 0.1 * direction)), 2)
        elif row == "audio_offset":
            settings[row] = max(-300, min(300, settings[row] + 10 * direction))
        else:
            return
        self.audio.set_volume(settings["sfx_volume"] / 100)
        self.audio.play("ui_move")
        self._save_rhythm_settings()

    # ---- teclas das pistas
    @property
    def lane_codes(self):
        return lane_key_codes(self.rhythm_settings["lane_keys"]) or lane_key_codes(DEFAULT_LANE_KEYS)

    @property
    def lane_labels(self):
        return [self._key_label(code) for code in self.lane_codes]

    @staticmethod
    def _key_label(code):
        name = pygame.key.name(code)
        short = {"left": "←", "right": "→", "up": "↑", "down": "↓", "space": "ESP", "left shift": "SHFT",
                 "right shift": "SHFT", "tab": "TAB"}
        return short.get(name, name.upper())[:4]

    def _set_lane_keys(self, names):
        """Troca as teclas das pistas (nomes do pygame) e salva; ignora combinações inválidas."""
        if lane_key_codes(names) is None:
            return False
        self.rhythm_settings = dict(self.rhythm_settings, lane_keys=[str(name) for name in names])
        self._save_rhythm_settings()
        return True

    def _start_rebind(self):
        self.audio.play("ui_confirm")
        self.rebind = {"slot": 0, "keys": list(self.rhythm_settings["lane_keys"])}
        self.state = "rebind"

    def _handle_rebind_key(self, key):
        rebind = self.rebind
        if key == pygame.K_ESCAPE:
            self.audio.play("ui_back")
            self.state = "settings"
            return
        name = pygame.key.name(key)
        if not name or key in RESERVED_KEYS:
            self.audio.play("error")
            self._set_toast("Essa tecla tem outra função. Escolha outra.")
            return
        keys, slot = rebind["keys"], rebind["slot"]
        if name in keys and keys.index(name) != slot:  # tecla já usada em outra pista: as duas trocam de lugar
            keys[keys.index(name)] = keys[slot]
        keys[slot] = name
        self.audio.play("ui_confirm")
        if slot >= 3:
            self._set_lane_keys(keys)
            self._set_toast("Teclas do ritmo: " + " ".join(self.lane_labels))
            self.state = "settings"
        else:
            rebind["slot"] = slot + 1

    def _save_rhythm_settings(self):
        try:
            save_settings(self.rhythm_settings)
        except OSError as error:
            logging.error("Não foi possível salvar os ajustes: %s", error)

    def _leave_settings(self):
        self.audio.play("ui_back")
        self._save_rhythm_settings()
        self.state = "menu"

    def _start_calibration(self):
        """Toca batidas regulares; o jogador aperta junto com o som e medimos o atraso."""
        self.audio.play("ui_confirm")
        self.calibration = {"start": self.clock_fn() + CALIBRATION_LEAD, "next": 0, "beats": [],
                            "taps": [], "done": False, "result": None, "flash": -10.0}
        self.state = "calibrate"

    def _update_calibration(self):
        calibration, now = self.calibration, self.clock_fn()
        if calibration is None or calibration["done"]:
            return
        while (calibration["next"] < CALIBRATION_BEATS
               and now >= calibration["start"] + calibration["next"] * CALIBRATION_INTERVAL):
            self.audio.play("tick", force=True)
            calibration["beats"].append(now)
            calibration["next"] += 1
        if calibration["next"] >= CALIBRATION_BEATS and now >= calibration["beats"][-1] + 0.6:
            calibration["done"] = True
            calibration["result"] = self._calibration_result()

    def _calibration_result(self):
        """Mediana do atraso entre cada batida e o toque mais próximo (ignora as 3 primeiras)."""
        calibration = self.calibration
        offsets = []
        for beat in calibration["beats"][3:]:
            near = [tap - beat for tap in calibration["taps"] if abs(tap - beat) <= 0.3]
            if near:
                offsets.append(min(near, key=abs))
        if len(offsets) < 6:
            return None
        offsets.sort()
        return int(round(max(-300, min(300, offsets[len(offsets) // 2] * 1000))))

    def _handle_calibration_key(self, key):
        calibration = self.calibration
        if key == pygame.K_ESCAPE:
            self.audio.play("ui_back")
            self.state = "settings"
            return
        if calibration["done"]:
            if key in (pygame.K_RETURN, pygame.K_SPACE):
                if calibration["result"] is None:
                    self._start_calibration()  # poucos toques: tenta de novo
                    return
                self.rhythm_settings["audio_offset"] = calibration["result"]
                self.rhythm_settings["input_offset"] = 0
                self._save_rhythm_settings()
                self.audio.play("success")
                self.state = "settings"
            return
        if key == pygame.K_SPACE or key in self.lane_codes:
            calibration["taps"].append(self.clock_fn())
            calibration["flash"] = self.clock_fn()

    # ------------------------------------------------------------------
    # Efeitos do show (multiplicador, combo)
    # ------------------------------------------------------------------
    def _collect_rhythm_events(self):
        styles = {2: ((124, 217, 169), "2X"), 3: ((120, 200, 255), "3X"), 4: ((255, 140, 220), "4X")}
        for kind, value in self.rhythm.events:
            if kind == "multiplier":
                color, label = styles.get(value, ((247, 203, 107), f"{value}X"))
                self._add_popup(label, color, big=True, sub_text="MULTIPLICADOR!")
                self._burst(color, 46)
                self.audio.play("success", 0.7)
            elif kind == "combo":
                self._add_popup(f"COMBO {value}!", (247, 203, 107), big=False)
                self._burst((247, 203, 107), 26)
            elif kind == "break":
                self._add_popup("COMBO PERDIDO", (255, 120, 100), big=False, duration=0.8)
        self.rhythm.events.clear()

    def _add_popup(self, text, color, big=False, sub_text=None, duration=1.2):
        self.popups.append({"text": text, "color": color, "big": big, "sub": sub_text,
                            "age": 0.0, "duration": duration})
        self.popups = self.popups[-3:]

    def _burst(self, color, count, center=(640, 330)):
        for _ in range(count):
            angle = random.uniform(0, math.tau)
            speed = random.uniform(160, 520)
            self.sparks.append([center[0], center[1], math.cos(angle) * speed, math.sin(angle) * speed,
                                0.0, random.uniform(0.5, 0.9), color, random.randint(2, 5)])

    def _update_effects(self, dt):
        for popup in self.popups:
            popup["age"] += dt
        self.popups = [p for p in self.popups if p["age"] < p["duration"]]
        for spark in self.sparks:
            spark[0] += spark[2] * dt
            spark[1] += spark[3] * dt
            spark[3] += 520 * dt  # gravidade
            spark[4] += dt
        self.sparks = [s for s in self.sparks if s[4] < s[5]]

    # ------------------------------------------------------------------
    # Salvamento
    # ------------------------------------------------------------------
    def _autosave(self):
        if self.state in ("end_name", "menu", "ranking"):
            return
        savegame.save_game({
            "difficulty": self.difficulty, "money": self.money, "debt": self.debt,
            "daily_payment": self.daily_payment, "day": self.day, "phase": self.phase,
            "score": self.score, "songs_performed": self.songs_performed,
            "missed_payments": self.missed_payments, "inventory": list(self.inventory),
            "player_position": list(self.player.rect.center),
            "clock_minutes": round(self.clock_minutes), "tired_day": self.tired_day,
            "rested_day": self.rested_day, "shows_today": dict(self.shows_today),
            "car": [round(self.car.position.x), round(self.car.position.y), round(self.car.heading)] if self.car else None,
            "paid_next": self.paid_next, "agiota_dead": self.agiota_dead, "stats": dict(self.stats),
            "cheat_money": self.cheat_money, "money_before_cheat": self.money_before_cheat,
        })

    def _load_saved_game(self):
        data = savegame.load_game()
        if data is None or data["difficulty"] not in DIFFICULTIES:
            self.has_save = False
            self.menu_options = self._build_menu()
            self.menu_index = 0
            self._set_toast("Não foi possível carregar o jogo salvo.")
            return
        self.difficulty = data["difficulty"]
        self.difficulty_index = self.difficulty_names.index(self.difficulty)
        self._start_new_game(announce=False)
        self.money, self.debt, self.daily_payment = data["money"], data["debt"], data["daily_payment"]
        self.day, self.phase, self.score = data["day"], data["phase"], data["score"]
        self.songs_performed, self.missed_payments = data["songs_performed"], data["missed_payments"]
        self.inventory = [item for item in data["inventory"] if item in ITEMS]
        self.clock_minutes = float(data.get("clock_minutes", 8 * 60))
        self.tired_day = bool(data.get("tired_day", False))
        self.rested_day = bool(data.get("rested_day", False))
        shows = data.get("shows_today", {})
        self.shows_today = ({k: int(v) for k, v in shows.items() if k in VENUES and isinstance(v, int)}
                            if isinstance(shows, dict) else {})
        if "fusca" in self.inventory:
            car = data.get("car")
            if isinstance(car, list) and len(car) == 3 and all(isinstance(v, (int, float)) for v in car):
                self.car = Car((car[0], car[1]), heading=car[2])
            else:
                self._spawn_car_near_shop()
        self.paid_next = bool(data.get("paid_next", False))
        self.agiota_dead = bool(data.get("agiota_dead", False))
        self.cheat_money = bool(data.get("cheat_money", False))
        before = data.get("money_before_cheat", 0)
        self.money_before_cheat = before if isinstance(before, int) else 0
        saved_stats = data.get("stats")
        if isinstance(saved_stats, dict):
            for key, default in new_stats().items():
                value = saved_stats.get(key, default)
                if isinstance(value, type(default)) or (isinstance(default, float) and isinstance(value, int)):
                    self.stats[key] = value
        self.player.reset_position(tuple(int(v) for v in data["player_position"]))
        self._rescue_from_walls()
        self.camera.update(self.player)
        self._refresh_shop_stock()
        self._set_toast(f"Jogo carregado: dia {self.day}.")
        logging.info("Jogo carregado do save (dia %s)", self.day)

    def on_quit(self):
        """Chamado ao fechar a janela: guarda a partida em andamento."""
        if self.state in ("playing", "shop", "sleep_confirm", "chase", "rhythm_result", "paused"):
            self._autosave()
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()

    # ------------------------------------------------------------------
    # Fim de jogo e ranking
    # ------------------------------------------------------------------
    def _finish_game(self, result, reason, ending=None):
        self.end_ending = ending or ("trem" if result == "vitória" else "pego")
        self.stats["days"] = self.day
        self.victory_bonus = 0
        if result == "vitória":
            # Escapar mais cedo e com mais dinheiro rende mais pontos.
            money_bonus = 0 if self.stats.get("cheat") else max(0, self.money) // 10  # dinheiro do código não vale
            self.victory_bonus = 300 + max(0, 30 - self.day) * 20 + money_bonus
            self.score += self.victory_bonus
        savegame.delete_save()
        self.has_save = False
        self.audio.play("win" if result == "vitória" else "lose")
        self.end_result = result
        self.end_reason = reason
        self.result_saved = False
        self.last_rank_id = self.last_rank_position = None
        self.player_name = ""
        self.state = "end_name"
        logging.info("Fim de jogo: %s - %s; score=%s", result, reason, self.score)

    def _after_name_entry(self):
        self.rank_return_state = "menu"
        self.ranking_filter = None
        self.ranking_index = max(0, min(9, (self.last_rank_position or 1) - 1)) if self.result_saved else 0
        self.menu_options = self._build_menu()
        self.menu_index = 0
        self.state = "ranking"

    def _handle_name_entry(self, event):
        if event.key == pygame.K_RETURN:
            entry = self.ranking.save(
                self.player_name or "Jogador",
                self.score,
                self.day,
                self.difficulty,
                self.end_result or "fim",
                ending=self.end_ending or "",
                stats=self.stats,
            )
            saved = bool(entry)
            if saved:
                self.last_rank_id = entry
                self.last_rank_position = self.ranking.position(entry)
                logging.info("Pontuação salva no ranking (posição %s)", self.last_rank_position)
            else:
                self._set_toast("Não foi possível salvar no ranking (erro no banco de dados).", seconds=4)
            self.result_saved = saved
            self._after_name_entry()
        elif event.key == pygame.K_ESCAPE:
            self._after_name_entry()
        elif event.key == pygame.K_BACKSPACE:
            self.player_name = self.player_name[:-1]
        elif event.unicode and event.unicode.isprintable() and not event.unicode.isspace():
            if len(self.player_name) < 16:
                self.player_name += event.unicode
