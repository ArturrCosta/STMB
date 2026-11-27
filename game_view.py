"""Renderização: mundo com zoom, HUD, menus, loja, ranking, minigame de ritmo e mensagens.

`ViewMixin` é uma das partes da classe `Game` (ver game.py). Só desenha e registra os
botões clicáveis da tela atual; as regras ficam nos outros módulos.
"""

import math

import pygame

import ui
from car import Car
from combat import draw_revolver
from config import (CALIBRATION_BEATS, DAY_END, DAY_START, DIFFICULTY_TEXT, HELP_LINES, HENCHMEN_PER_MISS, ITEMS,
                    NIGHT_DANGER, ORANGE_TEXT, REST_BEFORE, SETTINGS_ROWS, VENUES, VIEW_SIZE, ZONES)
from npc import Capanga
from ranking import ENDINGS
from rhythm import next_bonus


class ViewMixin:
    """Desenho de todas as telas do jogo e dos botões clicáveis."""

    # ------------------------------------------------------------------
    # Renderização
    # ------------------------------------------------------------------
    def draw(self, screen):
        self.buttons = []
        world = self._world_surface()
        world.fill((38, 43, 45))
        self.camera.update(self.player)
        self.tiled_map.draw(world, self.camera)
        for trap in self.traps:
            trap.draw(world, self.camera)
        self._draw_characters(world)
        for bullet in self.bullets:
            bullet.draw(world, self.camera)
        self._draw_world_sparks(world)
        self.zoom = screen.get_width() / world.get_width()
        pygame.transform.scale(world, screen.get_size(), screen)  # vizinho mais próximo: pixel art nítida
        self._draw_daylight(screen)
        self._draw_zones(screen)
        self._draw_stun_bar(screen)
        if self.state in ("playing", "chase"):
            self._draw_banner(screen)
            if self._armed() and not self.driving:
                self._draw_crosshair(screen)

        if self.state == "menu":
            self._draw_menu(screen)
        elif self.state == "help":
            self._draw_help(screen)
        elif self.state == "settings":
            self._draw_settings(screen)
        elif self.state == "calibrate":
            self._draw_calibration(screen)
        elif self.state == "rebind":
            self._draw_rebind(screen)
        elif self.state == "playing":
            self._draw_hud(screen)
            self._draw_home_arrow(screen)
            self._draw_interaction_prompt(screen)
        elif self.state == "shop":
            self._draw_hud(screen)
            self._draw_shop(screen)
        elif self.state == "sleep_confirm":
            self._draw_hud(screen)
            self._draw_sleep_confirm(screen)
        elif self.state == "rhythm":
            self._draw_rhythm(screen)
        elif self.state == "venue_info":
            self._draw_venue_info(screen)
        elif self.state == "rhythm_result":
            self._draw_rhythm_result(screen)
        elif self.state == "chase":
            self._draw_hud(screen)
            self._draw_chase(screen)
        elif self.state == "paused":
            self._draw_hud(screen)
            self._draw_paused(screen)
        elif self.state == "ranking":
            self._draw_ranking(screen)
        elif self.state == "end_name":
            self._draw_end_name(screen)

        if self.toast_timer > 0 and self.state in ("menu", "settings", "playing", "shop", "sleep_confirm", "chase"):
            self._draw_toast(screen)

    def _world_surface(self):
        if self._world is None:
            self._world = pygame.Surface(VIEW_SIZE)
            if pygame.display.get_surface() is not None:
                self._world = self._world.convert()
        return self._world

    def _to_screen(self, world_pos):
        """Posição do mundo -> pixel da janela (com o zoom da câmera)."""
        zoom = getattr(self, "zoom", 1280 / VIEW_SIZE[0])
        return ((world_pos[0] - self.camera.x) * zoom, (world_pos[1] - self.camera.y) * zoom)

    def _draw_banner(self, screen):
        banner = self.banner
        if not banner:
            return
        if banner["age"] > 3.2:
            return
        grow = min(1.0, banner["age"] / 0.25)
        fade = min(1.0, (3.2 - banner["age"]) / 0.6)
        image = self.font_combo.render(banner["text"], True, ui.GOLD)
        shadow = self.font_combo.render(banner["text"], True, (20, 12, 8))
        if grow < 1:
            size = (max(1, round(image.get_width() * (0.6 + 0.4 * grow))), max(1, round(image.get_height() * (0.6 + 0.4 * grow))))
            image, shadow = pygame.transform.smoothscale(image, size), pygame.transform.smoothscale(shadow, size)
        image.set_alpha(round(255 * fade))
        shadow.set_alpha(round(200 * fade))
        rect = image.get_rect(center=(screen.get_width() // 2, 250))
        screen.blit(shadow, rect.move(3, 4))
        screen.blit(image, rect)

    def _draw_crosshair(self, screen):
        x, y = self.mouse_pos
        if not (0 <= x < screen.get_width() and 0 <= y < screen.get_height()):
            return
        color = (255, 120, 100) if self.shot_cooldown <= 0 else (150, 150, 150)
        pygame.draw.circle(screen, color, (x, y), 11, 2)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pygame.draw.line(screen, color, (x + dx * 6, y + dy * 6), (x + dx * 16, y + dy * 16), 2)

    def _draw_world_sparks(self, world):
        for x, y, _, _, age, life, color in self.world_sparks:
            size = max(1, round(3 * (1 - age / life)))
            pygame.draw.circle(world, color, (round(x - self.camera.x), round(y - self.camera.y)), size)

    def _daylight(self):
        """Cor e opacidade do "céu" sobre o mapa conforme a hora (pôr do sol, noite, amanhecer)."""
        hour = self.clock_minutes / 60
        if hour < 3:
            hour += 24
        keys = ((3, (12, 18, 60, 130)), (5, (12, 18, 60, 125)), (6.5, (255, 160, 110, 40)), (8, (255, 200, 150, 0)),
                (16.5, (255, 170, 90, 0)), (18, (255, 140, 60, 50)), (19.5, (70, 50, 110, 95)),
                (21, (16, 24, 70, 120)), (27, (12, 18, 60, 130)), (32, (12, 18, 60, 130)))
        for (h0, c0), (h1, c1) in zip(keys, keys[1:]):
            if h0 <= hour <= h1:
                k = (hour - h0) / (h1 - h0)
                return tuple(round(a + (b - a) * k) for a, b in zip(c0, c1))
        return (10, 15, 45, 140)

    def _draw_daylight(self, screen):
        color = self._daylight()
        if color[3] <= 0:
            return
        if getattr(self, "_tint", None) is None or self._tint.get_size() != screen.get_size():
            self._tint = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        self._tint.fill(color)
        screen.blit(self._tint, (0, 0))

    def _draw_zones(self, screen):
        night = self._daylight()[3] > 80
        for zone in ZONES:
            x, y = (round(v) for v in self._to_screen(zone["position"]))
            if x < -160 or x > screen.get_width() + 160 or y < -70 or y > screen.get_height() + 70:
                continue
            status = self._venue_status(zone["id"]) if zone["id"] in VENUES else None
            dim = status is not None and not status[0]
            color = tuple(c // 2 + 40 for c in zone["color"]) if dim else zone["color"]
            if night and not dim:  # letreiro aceso à noite
                glow = pygame.Surface((90, 90), pygame.SRCALPHA)
                pygame.draw.circle(glow, color + (60,), (45, 45), 44)
                pygame.draw.circle(glow, color + (90,), (45, 45), 34)
                screen.blit(glow, (x - 45, y - 45))
            pygame.draw.circle(screen, (18, 23, 25), (x, y + 2), 25)
            pygame.draw.circle(screen, color, (x, y), 22)
            pygame.draw.circle(screen, (255, 255, 255), (x, y), 22, 3)

            label = self.font_label.render(zone["name"], True, ui.INK)
            lines = [label]
            if status is not None:
                lines.append(self.font_tiny.render(status[1], True, status[2]))
            width = max(line.get_width() for line in lines) + 16
            height = sum(line.get_height() for line in lines) + 6
            box = pygame.Rect(0, 0, width, height)
            box.midtop = (x, y + 28)
            ui.panel(screen, box, fill=(14, 19, 24, 225), border=None, radius=7)
            top = box.y + 3
            for line in lines:
                screen.blit(line, line.get_rect(midtop=(x, top)))
                top += line.get_height()

    def _draw_player(self, screen, camera):
        pygame.draw.ellipse(screen, (24, 28, 30), self.camera.apply(pygame.Rect(
            self.player.hitbox.centerx - 12, self.player.hitbox.bottom - 5, 24, 9)))
        if self._armed() and self.aim.y < 0:  # mirando para cima: a arma fica atrás do corpo
            self._draw_gun(screen, camera)
        screen.blit(self.player.image, camera.apply(self.player.rect))
        if self._armed() and self.aim.y >= 0:
            self._draw_gun(screen, camera)

    def _draw_gun(self, screen, camera):
        origin = self._gun_origin()
        hand = (origin.x - camera.x + self.aim.x * 7, origin.y - camera.y + self.aim.y * 4)
        draw_revolver(screen, hand, self.aim)

    def _draw_characters(self, screen):
        """Desenha jogador, moradores e agiota ordenados pela altura dos pés (profundidade)."""
        width, height = screen.get_width(), screen.get_height()
        drawables = [] if self.driving else [(self.player.hitbox.bottom, self._draw_player)]
        if self.car is not None:
            drawables.append((self.car.sort_y, self.car.draw))
        for body in self.fallen:
            drawables.append((body.sort_y, body.draw))
        for walker in self.npcs + self.hunters + self.muggers + self.fleeing:
            x = walker.position.x - self.camera.x
            y = walker.position.y - self.camera.y
            if -60 <= x <= width + 60 and -80 <= y <= height + 80:
                drawables.append((walker.sort_y, walker.draw))
        for _, draw in sorted(drawables, key=lambda item: item[0]):
            draw(screen, self.camera)

    def _draw_edge_arrow(self, screen, world_pos, color, label=None, on_screen=True):
        """Seta na borda da tela apontando para algo fora de vista (agiota, casa...)."""
        width, height = screen.get_width(), screen.get_height()
        x, y = self._to_screen(world_pos)
        if 0 <= x <= width and 0 <= y <= height:
            if not on_screen:
                return
            # Está na tela: seta pulando em cima do alvo.
            bounce = abs(math.sin(self.clock_fn() * 5)) * 8
            ui.arrow(screen, (x, y - 34 - bounce), pygame.Vector2(0, 1), color, size=22)
            return
        center = pygame.Vector2(width / 2, height / 2)
        direction = pygame.Vector2(x, y) - center
        if direction.length_squared() == 0:
            return
        direction.normalize_ip()
        top_margin = 150  # não cobrir o HUD
        reach_x = (width / 2 - 40) / max(abs(direction.x), 1e-3)
        reach_y = ((height / 2 - top_margin) if direction.y < 0 else (height / 2 - 90)) / max(abs(direction.y), 1e-3)
        tip = center + direction * min(reach_x, reach_y)
        ui.arrow(screen, tip, direction, color, size=28)
        if label:
            ui.text(screen, label, self.font_label, ui.INK, shadow=True, center=tuple(tip - direction * 44))

    def _draw_agiota_arrow(self, screen):
        for hunter in self.hunters:
            label = "CAPANGA" if isinstance(hunter, Capanga) else "AGIOTA"
            self._draw_edge_arrow(screen, hunter.position, (230, 70, 60), label, on_screen=False)

    def _draw_home_arrow(self, screen):
        if self._should_go_home():
            home = next(zone for zone in ZONES if zone["id"] == "home")
            self._draw_edge_arrow(screen, home["position"], (120, 170, 255), "CASA")

    def _draw_stun_bar(self, screen):
        player = self.player
        if player.stunned_timer <= 0 or not player.stun_duration:
            return
        x, top = self._to_screen((player.rect.centerx, player.rect.top))
        ratio = player.stunned_timer / player.stun_duration
        bar = pygame.Rect(0, 0, 58, 9)
        bar.midbottom = (x, top - 6)
        ui.panel(screen, bar.inflate(6, 6), fill=(14, 19, 24, 230), border=None, radius=6)
        ui.bar(screen, bar, ratio, (255, 200, 90), back=(60, 50, 40))
        ui.text(screen, f"{self.stun_label} {player.stunned_timer:0.1f}s", self.font_label, (255, 214, 120),
                shadow=True, midbottom=(x, bar.y - 4))
        spin = self.clock_fn() * 6
        for k in range(3):  # estrelinhas girando em volta da cabeça
            angle = spin + k * math.tau / 3
            star = (round(x + math.cos(angle) * 14), round(top + 8 + math.sin(angle) * 5))
            pygame.draw.circle(screen, (255, 230, 120), star, 3)

    def _draw_chase(self, screen):
        remaining = max(0.0, self.chase_timer)
        box = pygame.Rect(0, 0, 400, 66)
        box.midbottom = (screen.get_width() // 2, screen.get_height() - 110)
        ui.panel(screen, box, border=(196, 48, 43), width=2)
        title = "FUJA DO AGIOTA!" if len(self.hunters) <= 1 else f"FUJA! {len(self.hunters)} CAÇADORES"
        ui.text(screen, title, self.font_large, (255, 150, 140), midleft=(box.x + 18, box.y + 24))
        ui.text(screen, f"{remaining:0.1f}s", self.font_large, ui.INK, midright=(box.right - 18, box.y + 24))
        ratio = remaining / self.chase_window if self.chase_window else 0.0
        ui.bar(screen, (box.x + 18, box.bottom - 18, box.width - 36, 8), ratio, (230, 70, 60))
        self._draw_agiota_arrow(screen)

    def _period(self):
        minutes = self.clock_minutes
        if minutes < 6 * 60:
            return "Madrugada", (150, 160, 220)
        if minutes < 12 * 60:
            return "Manhã", (255, 214, 120)
        if minutes < 18 * 60:
            return "Tarde", ORANGE_TEXT
        if minutes < 24 * 60:
            return "Noite", (176, 150, 240)
        return "Madrugada", (150, 160, 220)

    def _draw_timeline(self, screen, rect):
        """Linha do dia (08h -> 03h) com períodos coloridos e marcador da hora atual."""
        rect = pygame.Rect(rect)
        span = DAY_END - DAY_START
        segments = ((8, 12, (230, 196, 110)), (12, 18, (226, 150, 80)), (18, 24, (130, 110, 205)), (24, 27, (70, 82, 150)))
        pygame.draw.rect(screen, (40, 50, 58), rect, border_radius=4)
        for start, end, color in segments:
            x0 = rect.x + round(rect.width * (start * 60 - DAY_START) / span)
            x1 = rect.x + round(rect.width * (end * 60 - DAY_START) / span)
            pygame.draw.rect(screen, color, (x0, rect.y, max(1, x1 - x0 - 1), rect.height))
        ratio = max(0.0, min(1.0, (self.clock_minutes - DAY_START) / span))
        mx = rect.x + round(rect.width * ratio)
        pygame.draw.rect(screen, (8, 10, 12, 0), (mx - 2, rect.y - 4, 4, rect.height + 8))
        pygame.draw.rect(screen, ui.INK, (mx - 1, rect.y - 4, 3, rect.height + 8), border_radius=1)
        pygame.draw.polygon(screen, ui.INK, [(mx - 5, rect.y - 8), (mx + 6, rect.y - 8), (mx + 1, rect.y - 3)])
        for hour, label in ((8, "08h"), (12, "12h"), (18, "18h"), (24, "00h"), (27, "03h")):
            x = rect.x + round(rect.width * (hour * 60 - DAY_START) / span)
            ui.text(screen, label, self.font_label, ui.MUTED, midtop=(min(max(x, rect.x + 10), rect.right - 10), rect.bottom + 1))

    def _draw_hud(self, screen):
        hour = (self.clock_minutes / 60) % 24
        period, period_color = self._period()

        # Relógio e dia
        card = ui.panel(screen, (12, 10, 330, 104))
        ui.sky_icon(screen, (card.x + 34, card.y + 38), hour)
        ui.text(screen, f"DIA {self.day}", self.font_label, ui.MUTED, topleft=(card.x + 64, card.y + 10))
        ui.text(screen, self._clock_text(), self.font_big_number, ui.INK, topleft=(card.x + 62, card.y + 20))
        ui.text(screen, period, self.font, period_color, midleft=(card.x + 166, card.y + 40))
        self._draw_timeline(screen, (card.x + 18, card.y + 72, card.width - 36, 8))

        # Dinheiro e dívida
        card = ui.panel(screen, (352, 10, 300, 104))
        ui.text(screen, "DINHEIRO", self.font_label, ui.MUTED, topleft=(card.x + 18, card.y + 10))
        ui.coin(screen, (card.x + 30, card.y + 44))
        ui.text(screen, ui.money(self.money), self.font_big_number, ui.GREEN, midleft=(card.x + 50, card.y + 44))
        ui.text(screen, "DÍVIDA COM O AGIOTA", self.font_label, ui.MUTED, topleft=(card.x + 18, card.y + 68))
        ui.text(screen, "acabou" if self.agiota_dead else ui.money(self.debt), self.font,
                ui.GREEN if self.agiota_dead else (255, 160, 140), topright=(card.right - 18, card.y + 66))

        self._draw_charge_card(screen)

        # Progresso
        card = ui.panel(screen, (962, 10, 306, 104))
        ui.text(screen, f"FASE {self.phase}", self.font_label, ui.GOLD, topleft=(card.x + 18, card.y + 10))
        ui.text(screen, self.difficulty.upper(), self.font_label, ui.MUTED, topright=(card.right - 18, card.y + 10))
        ui.text(screen, "Pontos", self.font_small, ui.MUTED, topleft=(card.x + 18, card.y + 28))
        ui.text(screen, f"{self.score:,}".replace(",", "."), self.font, ui.INK, topright=(card.right - 18, card.y + 26))
        clothes = sum(1 for item in self.inventory if ITEMS[item]["kind"] == "roupa")
        ui.text(screen, "Roupas", self.font_small, ui.MUTED, topleft=(card.x + 18, card.y + 52))
        for k in range(3):
            box = pygame.Rect(card.right - 18 - (3 - k) * 22, card.y + 56, 16, 16)
            pygame.draw.rect(screen, ui.GOLD if k < clothes else (50, 60, 68), box, border_radius=4)
        ui.text(screen, "Se faltar", self.font_small, ui.MUTED, topleft=(card.x + 18, card.y + 76))
        next_henchmen = HENCHMEN_PER_MISS * self.missed_payments
        threat = "agiota" if not next_henchmen else f"agiota + {next_henchmen} capangas"
        if self.agiota_dead:
            threat = "ninguém"
        elif self.paid_next:
            threat = "ninguém (paga)"
        ui.text(screen, threat, self.font_small, (255, 140, 120) if next_henchmen and threat.startswith("agiota")
                else ui.INK, topright=(card.right - 18, card.y + 76))

        # Etiquetas de estado
        x = 12
        chips = []
        if self.tired_day and not self.driving:
            chips.append(("Cansado: 35% mais lento hoje", ORANGE_TEXT))
        elif self.rested_day and not self.driving:
            chips.append(("Descansado: +10% de velocidade", ui.GREEN))
        if self.driving and self.car is not None and self.car.on_grass:
            chips.append(("Grama: Fusca 25% mais lento", ORANGE_TEXT))
        elif self.driving:
            chips.append(("No Fusca: E para sair", ui.BLUE))
        if self.clock_minutes >= NIGHT_DANGER:
            chips.append(("Noite: assaltantes nas ruas", (255, 120, 140)))
        elif self._should_go_home() and self.state == "playing":
            chips.append(("Hora de ir para casa dormir", (120, 170, 255)))
        for label, color in chips:
            rect = ui.chip(screen, self.font_small, label, color, topleft=(x, 122))
            x = rect.right + 8

    def _draw_charge_card(self, screen):
        """Cartão da cobrança: valor, quanto falta e o botão para pagar adiantado (B)."""
        if self.agiota_dead:
            card = ui.panel(screen, (662, 10, 290, 104), border=ui.GREEN)
            ui.text(screen, "AGIOTA DERRUBADO", self.font_label, ui.GREEN, topleft=(card.x + 18, card.y + 10))
            ui.text(screen, "Sem cobranças", self.font_big_number, ui.INK, midleft=(card.x + 18, card.y + 44))
            ui.text(screen, "durma em casa para encerrar", self.font_label, ui.MUTED, midtop=(card.centerx, card.y + 76))
            return
        amount = self._next_payment()
        covered = self.money >= amount
        border = ui.GREEN if self.paid_next else (ui.GOLD if covered else (200, 90, 80))
        card = ui.panel(screen, (662, 10, 290, 104), border=border, width=2 if covered and not self.paid_next else 1)
        ui.text(screen, f"COBRANÇA DO DIA {self.day + 1}", self.font_label, ui.MUTED, topleft=(card.x + 18, card.y + 10))
        ui.text(screen, ui.money(amount), self.font_big_number, ui.GREEN if self.paid_next else ORANGE_TEXT,
                midleft=(card.x + 18, card.y + 44))
        if self.paid_next:
            ui.text(screen, "PAGA", self.font, ui.GREEN, midright=(card.right - 18, card.y + 44))
            ui.text(screen, "o agiota não vem atrás de você", self.font_label, ui.MUTED,
                    midtop=(card.centerx, card.y + 76))
            return
        status = "Dá para pagar" if covered else f"Faltam {ui.money(amount - self.money)}"
        ui.text(screen, status, self.font_small, ui.GREEN if covered else ui.RED, midright=(card.right - 18, card.y + 44))
        button = pygame.Rect(card.x + 14, card.y + 68, card.width - 28, 26)
        if covered:
            hovered = button.collidepoint(self.mouse_pos)
            ui.panel(screen, button, fill=(60, 50, 20, 255) if hovered else (44, 38, 18, 255), border=ui.GOLD, radius=8)
            ui.text(screen, "B  PAGAR AGORA", self.font_label, ui.GOLD, center=button.center)
            if self.state in ("playing", "chase"):
                self.buttons.append((button, self._pay_now))
        else:
            ui.bar(screen, (card.x + 18, card.y + 72, card.width - 36, 8), self.money / max(1, amount), (230, 110, 90))
            ui.text(screen, "sem pagar até as 03:00, o agiota vem", self.font_label, ui.MUTED,
                    midtop=(card.centerx, card.y + 84))

    def _draw_key_prompt(self, screen, title_text, detail, detail_color, border):
        title = self.font.render(title_text, True, ui.INK)
        sub_text = self.font_small.render(detail, True, detail_color) if detail else None
        width = 70 + title.get_width() + (sub_text.get_width() + 20 if sub_text else 0)
        box = pygame.Rect(0, 0, width, 48)
        box.midbottom = (screen.get_width() // 2, screen.get_height() - 24)
        ui.panel(screen, box, border=border, width=2, radius=14)
        key = pygame.Rect(box.x + 12, box.y + 10, 28, 28)
        pygame.draw.rect(screen, ui.INK, key, border_radius=6)
        ui.text(screen, "E", self.font, (20, 26, 30), center=key.center)
        screen.blit(title, title.get_rect(midleft=(key.right + 14, box.centery)))
        if sub_text:
            screen.blit(sub_text, sub_text.get_rect(midleft=(key.right + 34 + title.get_width(), box.centery + 1)))

    def _draw_interaction_prompt(self, screen):
        if self.driving:
            speed = round(self.car.speed / 340 * 60) if self.car else 0
            self._draw_key_prompt(screen, "Sair do Fusca", f"{speed} km/h" + ("  (grama: -25%)" if self.car.on_grass else ""),
                                  ORANGE_TEXT if self.car.on_grass else ui.MUTED, Car.BODY_COLOR)
            return
        zone = self._nearby_zone()
        if self._car_nearby() and (not zone or self.car.position.distance_to(self.player.hitbox.center)
                                   < pygame.Vector2(self.player.rect.center).distance_to(zone["position"])):
            self._draw_key_prompt(screen, "Entrar no Fusca", "rápido na rua, 25% mais lento na grama", ui.MUTED,
                                  Car.BODY_COLOR)
            return
        if not zone:
            return
        label = zone["name"].title()
        detail, detail_color = "", ui.MUTED
        venue = VENUES.get(zone["id"])
        if venue:
            have = sum(1 for item in self.inventory if ITEMS[item]["kind"] == "roupa")
            if have < venue["required"]:
                detail, detail_color = f"precisa de {venue['required']} peça(s) de roupa", ui.RED
            else:
                _, detail, detail_color = self._venue_status(zone["id"])
        elif zone["id"] == "home":
            detail = "dormir e encerrar o dia"
        elif zone["id"] == "shop":
            detail = "roupas, Fusca e passagem"
        elif zone["id"] == "station":
            detail = "embarcar (precisa de passagem)"
        title = self.font.render(label, True, ui.INK)
        sub_text = self.font_small.render(detail, True, detail_color) if detail else None
        width = 70 + title.get_width() + (sub_text.get_width() + 20 if sub_text else 0)
        box = pygame.Rect(0, 0, width, 48)
        box.midbottom = (screen.get_width() // 2, screen.get_height() - 24)
        ui.panel(screen, box, border=zone["color"], width=2, radius=14)
        key = pygame.Rect(box.x + 12, box.y + 10, 28, 28)
        pygame.draw.rect(screen, ui.INK, key, border_radius=6)
        ui.text(screen, "E", self.font, (20, 26, 30), center=key.center)
        screen.blit(title, title.get_rect(midleft=(key.right + 14, box.centery)))
        if sub_text:
            screen.blit(sub_text, sub_text.get_rect(midleft=(key.right + 34 + title.get_width(), box.centery + 1)))

    def _draw_menu(self, screen):
        self._draw_overlay(screen, alpha=188)
        box = ui.panel(screen, (330, 60, 620, 600), fill=(16, 22, 28, 240), border=(96, 114, 126), radius=18, width=2)
        ui.text(screen, "SONG TO MY BILLS", self.font_title, ui.GOLD, center=(640, 122))
        ui.text(screen, "Uma cidade, três palcos e uma dívida crescendo.", self.font_small, ui.MUTED, center=(640, 164))

        top, step = 214, 48
        for index, option in enumerate(self.menu_options):
            selected = index == self.menu_index
            row = pygame.Rect(box.x + 60, top + index * step - 20, box.width - 120, 40)
            if selected:
                ui.panel(screen, row, fill=(34, 46, 56, 255), border=ui.GOLD, radius=10)
            label = f"Dificuldade:  < {self.difficulty} >" if option == "Dificuldade" else option
            ui.text(screen, label, self.font_large, ui.GOLD if selected else ui.INK, center=row.center)
            self.buttons.append((row, lambda i=index: self._click_menu_option(i)))

        ui.text(screen, DIFFICULTY_TEXT[self.difficulty], self.font_small, ui.MUTED, center=(640, 572))
        ui.text(screen, "Setas: escolher   |   Laterais ou 1-2-3: dificuldade   |   ENTER: confirmar",
                self.font_small, (150, 165, 174), center=(640, 608))

    def _draw_settings(self, screen):
        self._draw_overlay(screen, alpha=200)
        box = ui.panel(screen, (300, 90, 680, 540), radius=16)
        ui.text(screen, "AJUSTES", self.font_title, ui.GOLD, center=(640, 140))
        s = self.rhythm_settings
        rows = {
            "volume": ("Volume da música", f"{s['volume']}%"),
            "sfx_volume": ("Volume dos efeitos e ambiente", f"{s['sfx_volume']}%"),
            "approach": ("Velocidade das notas", f"{3.2 - s['approach']:.1f}x"),
            "audio_offset": ("Sincronia do áudio", f"{s['audio_offset']:+d} ms"),
            "calibrate": ("Calibrar sincronia automaticamente", ""),
            "keys": ("Teclas do ritmo", "  ".join(self.lane_labels)),
            "keys_reset": ("Restaurar teclas padrão (D F J K)", ""),
            "back": ("Voltar", ""),
        }
        for index, key in enumerate(SETTINGS_ROWS):
            label, value = rows[key]
            y = 200 + index * 48
            selected = index == self.settings_index
            row = pygame.Rect(box.x + 30, y - 20, box.width - 60, 40)
            if selected:
                ui.panel(screen, row, fill=(34, 46, 56, 255), border=ui.GOLD, radius=10)
            ui.text(screen, label, self.font, ui.GOLD if selected else ui.INK, midleft=(row.x + 18, row.centery))
            if value:
                ui.text(screen, f"<  {value}  >" if selected and key not in ("keys",) else value, self.font, ui.INK, midright=(row.right - 18, row.centery))
            self.buttons.append((row, lambda i=index: self._click_setting(i)))
        hint = "Se as notas parecem adiantadas ou atrasadas em relação à música, use a calibração."
        ui.text(screen, hint, self.font_small, ui.MUTED, center=(640, 580))
        ui.text(screen, "Setas: escolher e ajustar   |   ENTER confirmar   |   ESC voltar", self.font_small, ui.MUTED, center=(640, 608))

    def _click_setting(self, index):
        self.settings_index = index
        self._handle_settings(pygame.K_RETURN)

    def _draw_rebind(self, screen):
        self._draw_overlay(screen, alpha=235)
        ui.panel(screen, (290, 110, 700, 500), radius=16)
        ui.text(screen, "TECLAS DO RITMO", self.font_title, ui.GOLD, center=(640, 165))
        rebind = self.rebind
        done = rebind["slot"] >= 4
        ui.text(screen, f"Aperte a tecla da pista {rebind['slot'] + 1} (da esquerda para a direita).",
                self.font, ui.INK, center=(640, 235))
        ui.text(screen, "Se a tecla já estiver em outra pista, as duas trocam de lugar.",
                self.font_small, ui.MUTED, center=(640, 270))
        colors = ((112, 203, 235), (250, 195, 104), (187, 151, 231), (124, 217, 169))
        for slot in range(4):
            x = 395 + slot * 170
            rect = pygame.Rect(0, 0, 130, 150)
            rect.center = (x, 400)
            current = slot == rebind["slot"] and not done
            ui.panel(screen, rect, fill=(34, 46, 56, 255) if current else (22, 30, 37, 255),
                     border=colors[slot] if current else ui.PANEL_BORDER, radius=14, width=3 if current else 1)
            label = self._key_label(pygame.key.key_code(rebind["keys"][slot]))
            ui.text(screen, label, self.font_title, colors[slot] if current else ui.INK, center=(x, 392))
            ui.text(screen, f"Pista {slot + 1}", self.font_small, ui.MUTED, center=(x, 450))
            self.buttons.append((rect, lambda s=slot: self._select_rebind_slot(s)))
        ui.text(screen, "Clique numa pista para refazer só ela   |   ESC cancela", self.font_small, ui.MUTED,
                center=(640, 570))

    def _select_rebind_slot(self, slot):
        self.rebind["slot"] = slot
        self.audio.play("ui_move")

    def _draw_calibration(self, screen):
        self._draw_overlay(screen, alpha=235)
        ui.panel(screen, (290, 110, 700, 500), radius=16)
        ui.text(screen, "CALIBRAR SINCRONIA", self.font_title, ui.GOLD, center=(640, 165))
        calibration = self.calibration
        if not calibration["done"]:
            lines = ("Você vai ouvir batidas regulares.",
                     f"Aperte ESPAÇO (ou {' '.join(self.lane_labels)}) junto com cada batida que ouvir.",
                     "Feche os olhos se quiser: o que importa é o som.")
            for index, line in enumerate(lines):
                ui.text(screen, line, self.font, ui.INK if index == 1 else ui.MUTED, center=(640, 225 + index * 34))
            age = self.clock_fn() - calibration["flash"]
            radius = 46 + (max(0.0, 0.25 - age) * 60 if age < 0.25 else 0)
            pygame.draw.circle(screen, (34, 46, 56), (640, 410), round(radius))
            pygame.draw.circle(screen, ui.GOLD if age < 0.15 else (90, 108, 118), (640, 410), round(radius), 4)
            ui.text(screen, f"{calibration['next']}/{CALIBRATION_BEATS}", self.font_large, ui.INK, center=(640, 410))
            ui.text(screen, "ESC cancela", self.font_small, ui.MUTED, center=(640, 575))
        else:
            result = calibration["result"]
            if result is None:
                ui.text(screen, "Não deu para medir: poucos toques no ritmo.", self.font, ui.RED, center=(640, 300))
                ui.text(screen, "ENTER tenta de novo   |   ESC volta", self.font_small, ui.MUTED, center=(640, 520))
            else:
                ui.text(screen, "Atraso medido", self.font, ui.MUTED, center=(640, 280))
                ui.text(screen, f"{result:+d} ms", self.font_title, ui.GREEN, center=(640, 335))
                ui.text(screen, "As notas e a avaliação dos toques vão compensar esse atraso.", self.font_small,
                        ui.MUTED, center=(640, 400))
                ui.text(screen, "ENTER salvar   |   ESC descartar", self.font, ui.INK, center=(640, 520))

    def _draw_help(self, screen):
        self._draw_overlay(screen, alpha=205)
        ui.panel(screen, (130, 40, 1020, 640), fill=(16, 22, 28, 245), border=(96, 114, 126), radius=18, width=2)
        ui.text(screen, "COMO JOGAR", self.font_title, ui.GOLD, center=(640, 92))
        for index, (title, line) in enumerate(HELP_LINES):
            y = 150 + index * 42
            ui.text(screen, title, self.font, ui.GOLD, midleft=(180, y))
            ui.text(screen, line, self.font_small, ui.INK, midleft=(330, y))
        ui.text(screen, "ENTER ou ESC para voltar", self.font_small, ui.MUTED, center=(640, 648))

    def _draw_shop(self, screen):
        self._draw_overlay(screen, alpha=150)
        box = ui.panel(screen, (300, 150, 680, 500), fill=(16, 22, 28, 245), border=(96, 114, 126), radius=18, width=2)
        ui.text(screen, "LOJA", self.font_title, ui.GOLD, center=(640, 198))
        ui.text(screen, "As roupas à venda mudam a cada dia. Roupas liberam palcos melhores.",
                self.font_small, ui.MUTED, center=(640, 238))
        if not self.shop_stock:
            ui.text(screen, "Sem estoque hoje. Volte amanhã!", self.font, ui.INK, center=(640, 380))
        kinds = {"roupa": "Roupa", "veiculo": "Veículo", "passagem": "Passagem", "arma": "Arma"}
        for index, item_key in enumerate(self.shop_stock):
            item = ITEMS[item_key]
            selected = index == self.shop_index
            row = pygame.Rect(box.x + 40, 276 + index * 52, box.width - 80, 44)
            ui.panel(screen, row, fill=(34, 46, 56, 255) if selected else (24, 32, 40, 255),
                     border=ui.GOLD if selected else None, radius=10)
            ui.text(screen, item["name"], self.font, ui.GOLD if selected else ui.INK, midleft=(row.x + 18, row.centery))
            ui.text(screen, kinds[item["kind"]], self.font_label, ui.MUTED, midleft=(row.x + 250, row.centery))
            owned = item_key in self.inventory
            affordable = self.money >= item["price"]
            price_color = ui.MUTED if owned else (ui.GREEN if affordable else ui.RED)
            ui.text(screen, "Já possui" if owned else ui.money(item["price"]), self.font, price_color,
                    midright=(row.right - 18, row.centery))
            self.buttons.append((row, lambda i=index: self._click_shop_item(i)))
        ui.coin(screen, (box.x + 52, box.bottom - 40))
        ui.text(screen, ui.money(self.money), self.font, ui.GREEN, midleft=(box.x + 70, box.bottom - 40))
        ui.text(screen, "ENTER: comprar   |   ESC: sair", self.font_small, ui.MUTED, midright=(box.right - 40, box.bottom - 40))

    def _click_shop_item(self, index):
        self.shop_index = index
        self._buy_selected_item()

    def _draw_sleep_confirm(self, screen):
        self._draw_overlay(screen, alpha=165)
        box = ui.panel(screen, (320, 190, 640, 360), fill=(16, 22, 28, 245), border=(96, 114, 126), radius=18, width=2)
        ui.text(screen, "DORMIR EM CASA", self.font_title, ui.GOLD, center=(640, 240))
        if self.agiota_dead:
            lines = [("O agiota caiu. Dormir agora encerra a história com vitória.", ui.GREEN),
                     ("Se preferir, continue jogando: dá para tocar e somar pontos", ui.INK),
                     ("ou fugir de trem quando quiser.", ui.INK)]
            for index, (line, color) in enumerate(lines):
                ui.text(screen, line, self.font_small, color, center=(640, 300 + index * 34))
            confirm = pygame.Rect(box.x + 60, box.bottom - 90, 240, 48)
            cancel = pygame.Rect(box.right - 300, box.bottom - 90, 240, 48)
            self._draw_button(screen, confirm, "ENTER  Encerrar", self._confirm_sleep, ui.GREEN)
            self._draw_button(screen, cancel, "ESC  Continuar", self._cancel_sleep, ui.BLUE)
            return
        amount = self._next_payment()
        early = self.clock_minutes < REST_BEFORE
        if self.paid_next:
            charge = (f"Cobrança de {ui.money(amount)} já paga: o agiota não vem atrás de você.", ui.GREEN)
        elif self.money >= amount:
            charge = (f"Cobrança de {ui.money(amount)} NÃO paga! Aperte B para pagar antes de dormir.", ORANGE_TEXT)
        else:
            charge = (f"Cobrança de {ui.money(amount)} não paga (faltam {ui.money(amount - self.money)}): "
                      "o agiota vai caçar você!", ui.RED)
        lines = [
            ("O dia acaba e você acorda às 08:00 do dia " + str(self.day + 1) + ".", ui.INK),
            charge,
            ("Antes da meia-noite: amanhã você acorda descansado (+10% de velocidade)." if early
             else "Já passou da meia-noite: sem bônus de descanso, mas evita o cansaço.", ui.GREEN if early else ORANGE_TEXT),
        ]
        for index, (line, color) in enumerate(lines):
            ui.text(screen, line, self.font_small, color, center=(640, 300 + index * 34))
        can_pay = not self.paid_next and self.money >= amount
        width = 176 if can_pay else 240
        confirm = pygame.Rect(box.x + 40, box.bottom - 90, width, 48)
        cancel = pygame.Rect(box.right - 40 - width, box.bottom - 90, width, 48)
        self._draw_button(screen, confirm, "ENTER  Dormir", self._confirm_sleep, ui.GREEN)
        if can_pay:
            pay = pygame.Rect(0, 0, width, 48)
            pay.midbottom = (box.centerx, confirm.bottom)
            self._draw_button(screen, pay, "B  Pagar", self._pay_now, ui.GOLD)
        self._draw_button(screen, cancel, "ESC  Ainda não", self._cancel_sleep, ui.RED)

    def _draw_button(self, screen, rect, label, action, color):
        hovered = rect.collidepoint(self.mouse_pos)
        pygame.draw.rect(screen, (34, 46, 54) if hovered else (24, 33, 40), rect, border_radius=10)
        pygame.draw.rect(screen, color, rect, 2, border_radius=10)
        self._text(screen, label, self.font, (245, 247, 248), center=rect.center)
        self.buttons.append((rect, action))

    def _draw_venue_info(self, screen):
        self._draw_overlay(screen, alpha=205)
        venue = VENUES[self.active_venue]
        info = self.venue_info
        self._panel(screen, pygame.Rect(300, 110, 680, 500))
        self._text(screen, venue["name"].upper(), self.font_title, (247, 203, 107), center=(640, 168))
        self._text(screen, venue["blurb"], self.font_small, (205, 217, 223), center=(640, 214))
        self._text(screen, venue["rule"], self.font_small, (160, 176, 185), center=(640, 242))

        available, status_text, status_color = self._venue_status(self.active_venue)
        opens, closes = venue["hours"]
        lines = [("Faixa", info["song"]), ("Nível", f"{info['level']}/5  ({self.difficulty})"),
                 ("Horário", f"{opens:02d}:00 às {closes % 24:02d}:00")]
        if info["ok"]:
            lines.insert(1, ("Duração", f"{info['duration']:.0f} s  |  {info['bpm']:.0f} BPM  |  {info['notes']} notas"))
        lines.append(("Cachê", f"até {ui.money(info['max_reward'])} (precisão) + bônus de até x4"))
        for index, (label, value) in enumerate(lines):
            y = 280 + index * 40
            self._text(screen, label, self.font, (247, 203, 107), (370, y))
            self._text(screen, value, self.font, (236, 240, 242), (510, y))
        if not info["ok"]:
            self._text(screen, "Música indisponível neste momento:", self.font_small, (255, 150, 120), center=(640, 488))
            self._text(screen, info["error"][:90], self.font_tiny, (255, 174, 139), center=(640, 510))
        else:
            ui.chip(screen, self.font_small, status_text, status_color, topleft=(370, 494))

        enter = pygame.Rect(340, 530, 280, 52)
        cancel = pygame.Rect(660, 530, 280, 52)
        self._draw_button(screen, enter, "ENTER  Entrar no palco", self._confirm_venue,
                          (124, 217, 169) if info["ok"] and available else (110, 110, 110))
        self._draw_button(screen, cancel, "ESC  Cancelar", self._cancel_venue, (255, 123, 105))

    def _draw_rhythm(self, screen):
        self._draw_overlay(screen, alpha=228)
        session = self.rhythm
        now = session.song_time()
        duration = session.map["duration"]
        self._text(screen, session.map["title"], self.font_large, (247, 203, 107), center=(640, 55))
        self._text(screen, VENUES[self.active_venue]["name"], self.font_small,
                   (200, 215, 220), center=(640, 91))
        stats = ui.panel(screen, (90, 200, 250, 190), radius=14)
        ui.text(screen, "PONTOS", self.font_label, ui.MUTED, topleft=(stats.x + 20, stats.y + 16))
        ui.text(screen, f"{session.score:,}".replace(",", "."), self.font_large, ui.INK, topleft=(stats.x + 20, stats.y + 30))
        ui.text(screen, "PRECISÃO", self.font_label, ui.MUTED, topleft=(stats.x + 20, stats.y + 74))
        ui.text(screen, f"{session.accuracy * 100:.1f}%", self.font_large, ui.INK, topleft=(stats.x + 20, stats.y + 88))
        ui.text(screen, "COMBO", self.font_label, ui.MUTED, topleft=(stats.x + 20, stats.y + 132))
        ui.text(screen, str(session.combo), self.font_large, ui.GOLD, topleft=(stats.x + 20, stats.y + 146))
        mult = session.multiplier
        mult_colors = {1: ui.MUTED, 2: (124, 217, 169), 3: (120, 200, 255), 4: (255, 140, 220)}
        pill = pygame.Rect(0, 0, 64, 34)
        pill.topright = (stats.right - 18, stats.y + 148)
        ui.panel(screen, pill, fill=(24, 32, 40, 255), border=mult_colors[mult], width=2, radius=10)
        ui.text(screen, f"x{mult}", self.font_large, mult_colors[mult], center=pill.center)
        steps = [25, 50, 100]
        upcoming = next((step for step in steps if session.combo < step), None)
        if upcoming:
            floor = max([0] + [step for step in steps if step <= session.combo])
            ui.bar(screen, (stats.x + 20, stats.bottom - 10, stats.width - 40, 4),
                   (session.combo - floor) / (upcoming - floor), mult_colors.get(mult + 1, ui.GOLD))
        judgment_colors = {"Perfect": (120, 230, 255), "Great": (124, 217, 169), "Good": (200, 230, 120),
                           "OK": (247, 203, 107), "Meh": (255, 170, 102), "Miss": (255, 110, 100)}
        if session.last_judgment and now - session.last_judgment_at < 0.7:
            age = now - session.last_judgment_at
            font = self.font_title if age < 0.08 else self.font_large
            ui.text(screen, session.last_judgment.upper(), font, judgment_colors[session.last_judgment],
                    shadow=True, center=(1040, 325))
        top, target = 130, self.rhythm_target_y
        colors = ((112, 203, 235), (250, 195, 104), (187, 151, 231), (124, 217, 169))
        # Faixa onde o toque ainda vale pontos (janela "Meh"); a parte central é a de acerto perfeito.
        speed_px = (target - top) / session.settings["approach"]
        band = pygame.Surface((400, max(2, round(speed_px * 0.44))), pygame.SRCALPHA)
        band.fill((255, 255, 255, 14))
        pygame.draw.rect(band, (255, 255, 255, 22), (0, band.get_height() // 2 - round(speed_px * 0.05), 400,
                                                     max(2, round(speed_px * 0.1))))
        for lane, x in enumerate(self.rhythm_lanes):
            track = pygame.Rect(x - 48, top, 96, 450)
            pygame.draw.rect(screen, (38, 50, 58) if lane in session.pressed else (25, 34, 41), track)
            pygame.draw.rect(screen, (66, 82, 91), track, 1)
            pygame.draw.circle(screen, colors[lane] if lane in session.pressed else (91, 109, 119),
                               (x, target), 32, 4)
            self._text(screen, self.lane_labels[lane], self.font_large, (245, 247, 248), center=(x, 607))
        hit_age = now - session.last_judgment_at
        if session.last_judgment != "Miss" and 0 <= hit_age < 0.32:
            radius = 34 + int(hit_age * 55)
            pygame.draw.circle(screen, colors[session.last_lane],
                               (self.rhythm_lanes[session.last_lane], target), radius, 2)
        screen.blit(band, band.get_rect(center=(640, target)))
        speed = (target - top) / session.settings["approach"]
        clip = screen.get_clip()
        screen.set_clip(pygame.Rect(440, top, 400, target - top + 33))
        for note in session.map["notes"]:
            if note["head"] is not None and (not note["duration"] or note["tail"] is not None):
                continue
            x = self.rhythm_lanes[note["lane"]]
            y = target - (note["time"] - now) * speed
            if note["duration"]:
                end_y = target - (note["time"] + note["duration"] - now) * speed
                if note["tail"] is None and end_y < target + 35 and y > top - 35:
                    body = pygame.Rect(x - 12, int(end_y), 24, max(1, int(y - end_y)))
                    pygame.draw.rect(screen, colors[note["lane"]], body, border_radius=10)
            if note["head"] is None and top - 35 <= y <= target + 35:
                pygame.draw.circle(screen, colors[note["lane"]], (x, int(y)), 27)
                pygame.draw.circle(screen, (245, 248, 249), (x, int(y)), 27, 2)
        screen.set_clip(clip)
        if session.crowd_meter:
            self._draw_crowd_bar(screen, session.crowd)
        pygame.draw.rect(screen, (54, 66, 74), (340, 654, 600, 8), border_radius=4)
        pygame.draw.rect(screen, (247, 203, 107),
                         (340, 654, int(600 * min(1, max(0, now / duration))), 8), border_radius=4)
        self._text(screen, f"{max(0, now):.0f}/{duration:.0f} s  |  ESC abandona",
                   self.font_small, (190, 202, 210), center=(640, 689))
        self._draw_effects(screen)

    def _outlined(self, text, font, color, outline=(10, 12, 16), width=4):
        base = font.render(text, True, color)
        shade = font.render(text, True, outline)
        surface = pygame.Surface((base.get_width() + width * 2, base.get_height() + width * 2), pygame.SRCALPHA)
        for dx in (-width, 0, width):
            for dy in (-width, 0, width):
                if dx or dy:
                    surface.blit(shade, (width + dx, width + dy))
        surface.blit(base, (width, width))
        return surface

    def _draw_effects(self, screen):
        """Popups grandes ("2X", "COMBO 50!") e faíscas, com entrada em "pop" e saída em fade."""
        for x, y, _, _, age, life, color, size in self.sparks:
            radius = max(1, round(size * (1 - age / life)))
            pygame.draw.circle(screen, color, (round(x), round(y)), radius)
        scale_fn = getattr(pygame.transform, "smoothscale", pygame.transform.scale)
        for index, popup in enumerate(self.popups):
            age, duration = popup["age"], popup["duration"]
            if "surface" not in popup:
                popup["surface"] = self._outlined(popup["text"], self.font_huge if popup["big"] else self.font_combo,
                                                  popup["color"])
                if popup["sub"]:
                    popup["sub_surface"] = self._outlined(popup["sub"], self.font_large, ui.INK, width=2)
            pop = 1.0 + 0.7 * max(0.0, 1 - age / 0.14) + 0.04 * math.sin(age * 18) * (age < 0.6)
            alpha = 255 if age < duration - 0.35 else round(255 * max(0.0, (duration - age) / 0.35))
            base = popup["surface"]
            image = scale_fn(base, (max(1, round(base.get_width() * pop)), max(1, round(base.get_height() * pop))))
            image.set_alpha(alpha)
            center_y = (300 if popup["big"] else 420) - round(age * 24) - (len(self.popups) - 1 - index) * 8
            screen.blit(image, image.get_rect(center=(640, center_y)))
            if popup.get("sub_surface") is not None:
                sub_image = popup["sub_surface"]
                sub_image.set_alpha(alpha)
                screen.blit(sub_image, sub_image.get_rect(midtop=(640, center_y + image.get_height() // 2 - 6)))
            if popup["big"] and age < 0.45:  # brilho nas bordas da tela
                glow = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
                strength = round(120 * (1 - age / 0.45))
                for k in range(6):
                    pygame.draw.rect(glow, popup["color"] + (max(0, strength - k * 20),),
                                     glow.get_rect().inflate(-k * 8, -k * 8), 4)
                screen.blit(glow, (0, 0))

    def _draw_crowd_bar(self, screen, crowd):
        """Energia da plateia (fase 2): verde = animada, vermelho = prestes a vaiar."""
        bar = pygame.Rect(884, 130, 24, 450)
        ratio = max(0.0, min(1.0, crowd / 100.0))
        color = (124, 217, 169) if ratio > 0.5 else (247, 203, 107) if ratio > 0.25 else (239, 92, 76)
        pygame.draw.rect(screen, (25, 34, 41), bar, border_radius=8)
        fill = round(bar.height * ratio)
        pygame.draw.rect(screen, color, (bar.x, bar.bottom - fill, bar.width, fill), border_radius=8)
        pygame.draw.rect(screen, (66, 82, 91), bar, 2, border_radius=8)
        self._text(screen, "PLATEIA", self.font_tiny, (200, 215, 220), center=(bar.centerx, bar.y - 14))
        if ratio <= 0.25:
            self._text(screen, "CUIDADO!", self.font_small, (255, 150, 120), center=(bar.centerx + 70, bar.centery))

    def _draw_rhythm_result(self, screen):
        self._draw_overlay(screen, alpha=225)
        box = ui.panel(screen, (280, 70, 720, 590), fill=(16, 22, 28, 245), border=(96, 114, 126), radius=18, width=2)
        result = self.rhythm_result
        if result["failed"]:
            ui.text(screen, "A PLATEIA TE VAIOU!", self.font_title, ui.RED, center=(640, 122))
        else:
            ui.text(screen, "FIM DO SHOW", self.font_title, ui.GOLD, center=(640, 122))
        ui.text(screen, f"{result['venue']}  -  {result['song']}", self.font, ui.MUTED, center=(640, 166))
        ui.text(screen, f"{result['accuracy'] * 100:.1f}%", self.font_combo, ui.INK,
                center=(640, 222))
        ui.text(screen, "PRECISÃO", self.font_label, ui.MUTED, center=(640, 258))
        ui.text(screen, f"Pontos {result['score']:,}".replace(",", ".") + f"     Maior combo {result['combo']}",
                self.font, ui.INK, center=(640, 292))
        counts = result["counts"]
        colors = {"Perfect": (120, 230, 255), "Great": (124, 217, 169), "Good": (200, 230, 120),
                  "OK": (247, 203, 107), "Meh": (255, 170, 102), "Miss": (255, 110, 100)}
        x = 318
        for name, color in colors.items():
            cell = pygame.Rect(x, 318, 100, 52)
            ui.panel(screen, cell, fill=(24, 32, 40, 255), border=None, radius=10)
            ui.text(screen, name.upper(), self.font_label, color, center=(cell.centerx, cell.y + 15))
            ui.text(screen, str(counts[name]), self.font, ui.INK, center=(cell.centerx, cell.y + 36))
            x += 108
        bonus = result.get("bonus")
        if bonus:
            label = f"{bonus[0].upper()}  x{bonus[1]:g} NO CACHÊ".replace(".", ",")
            badge = pygame.Rect(0, 0, self.font_large.size(label)[0] + 48, 62)
            badge.center = (640, 418)
            ui.panel(screen, badge, fill=(40, 34, 18, 255), border=ui.GOLD, width=3, radius=16)
            ui.text(screen, label, self.font_large, ui.GOLD, center=badge.center)
        if result["failed"]:
            ui.text(screen, "A energia da plateia zerou: sem cachê.", self.font_large, ORANGE_TEXT, center=(640, 500))
        else:
            ui.text(screen, f"+ {ui.money(result['reward'])}", self.font_combo, ui.GREEN, center=(640, 500))
            notes = []
            if result.get("factor", 1) < 1:
                notes.append(f"local repetido hoje: cachê {round(result['factor'] * 100)}%")
            upgrade = next_bonus(bonus)
            if upgrade:
                (name, value), need = upgrade
                notes.append(f"próximo bônus: {name} x{value:g} com {need} (até x4 com tudo Perfect)".replace(".", ",")
                             if value < 4 else f"próximo bônus: {name} x4 com {need}")
            for index, note in enumerate(notes):
                ui.text(screen, note, self.font_small, ui.MUTED, center=(640, 542 + index * 22))
        if result["lost_item"]:
            ui.text(screen, f"Apresentação ruim: perdeu {result['lost_item']}.", self.font_small, ORANGE_TEXT,
                    center=(640, 590))
        ui.text(screen, "ENTER continuar", self.font_small, ui.MUTED, center=(640, 630))

    def _draw_paused(self, screen):
        self._draw_overlay(screen, alpha=190)
        box = pygame.Rect(330, 200, 620, 300)
        self._panel(screen, box)
        self._text(screen, "PAUSADO", self.font_title, (247, 203, 107), center=(640, 275))
        self._text(screen, "ENTER/ESC continuar", self.font, (240, 244, 246), center=(640, 350))
        self._text(screen, "M salvar e voltar ao menu", self.font, (190, 202, 210), center=(640, 400))

    def _stat_cards(self):
        """(rótulo, valor) das estatísticas da partida para a tela final."""
        st = self.stats
        accuracy = f"{st['best_accuracy'] * 100:.1f}%" if st["shows"] else "-"
        bonus = f"{st['best_bonus']} x{st['best_bonus_mult']:g}".replace(".", ",") if st["best_bonus"] else "-"
        aim = f"{st['hits']}/{st['shots']}" if st["shots"] else "-"
        return [("Shows", str(st["shows"])), ("Cachês", ui.money(st["earned"])), ("Melhor precisão", accuracy),
                ("Maior combo", str(st["best_combo"])), ("Melhor bônus", bonus),
                ("Cobranças pagas", str(st["payments"])), ("Caçadas / fugas", f"{st['chases']} / {st['escapes']}"),
                ("Armadilhas", str(st["traps"])), ("Assaltos sofridos", str(st["robberies"])),
                ("Tiros certos", aim)]

    def _draw_end_name(self, screen):
        self._draw_overlay(screen, alpha=215)
        win = self.end_result == "vitória"
        box = pygame.Rect(170, 60, 940, 600)
        self._panel(screen, box, border=ui.GOLD if win else ui.RED)
        title = {"agiota": "O AGIOTA CAIU!", "trem": "VOCÊ ESCAPOU!"}.get(self.end_ending, "VOCÊ ESCAPOU!") \
            if win else "FIM DE JOGO"
        ui.text(screen, title, self.font_title, ui.GREEN if win else ui.RED, center=(640, 112))
        ui.text(screen, self.end_reason, self.font, ui.INK, center=(640, 158))
        ui.text(screen, f"{self.score:,}".replace(",", ".") + " pontos", self.font_combo, ui.GOLD, center=(640, 212))
        detail = f"{self.day} dia(s)  ·  {self.difficulty}  ·  {ENDINGS.get(self.end_ending, '')}"
        if self.victory_bonus:
            detail += f"  ·  bônus de vitória +{self.victory_bonus}"
        ui.text(screen, detail, self.font_small, ui.MUTED, center=(640, 252))
        # Estatísticas em duas fileiras de cartões.
        for index, (label, value) in enumerate(self._stat_cards()):
            column, row = index % 5, index // 5
            cell = pygame.Rect(box.x + 30 + column * 178, 282 + row * 74, 166, 64)
            ui.panel(screen, cell, fill=(24, 32, 40, 255), border=None, radius=10)
            ui.text(screen, label.upper(), self.font_label, ui.MUTED, center=(cell.centerx, cell.y + 18))
            ui.text(screen, value, self.font, ui.INK, center=(cell.centerx, cell.y + 43))
        ui.text(screen, "Digite seu nome para o ranking:", self.font, ui.INK, center=(640, 470))
        name = self.player_name or "Jogador"
        field = pygame.Rect(0, 0, 420, 56)
        field.center = (640, 524)
        ui.panel(screen, field, fill=(10, 14, 18, 255), border=ui.GOLD, radius=12, width=2)
        cursor = "_" if int(self.clock_fn() * 2) % 2 == 0 else " "
        ui.text(screen, name + cursor, self.font_large, (255, 255, 255), center=field.center)
        ui.text(screen, "ENTER salvar no ranking   |   ESC pular", self.font_small, ui.MUTED, center=(640, 600))

    def _draw_ranking(self, screen):
        self._draw_overlay(screen, alpha=215)
        box = pygame.Rect(90, 30, 1100, 660)
        self._panel(screen, box)
        ui.text(screen, "RANKING", self.font_title, ui.GOLD, center=(640, 72))
        filter_name = self.ranking_filter or "Todas as dificuldades"
        ui.text(screen, f"<  {filter_name}  >", self.font, ui.INK, center=(640, 112))
        if self.result_saved and self.last_rank_position:
            ui.text(screen, f"Sua partida ficou em #{self.last_rank_position} no geral.", self.font_small, ui.GREEN,
                    center=(640, 140))

        # Recordes do filtro.
        records = self.ranking.records(self.ranking_filter)
        if not isinstance(records, dict):
            records = {}
        def record(key, fmt):
            value = records.get(key)
            return (fmt(value[1]), value[0]) if value else ("-", "")
        cards = [("Partidas", (str(records.get("games", 0)), f"{records.get('wins', 0)} vitória(s)")),
                 ("Maior pontuação", record("score", lambda v: f"{v:,}".replace(",", "."))),
                 ("Melhor precisão", record("accuracy", lambda v: f"{v * 100:.1f}%")),
                 ("Maior combo", record("combo", str)),
                 ("Mais dias", record("days", str))]
        for index, (label, (value, owner)) in enumerate(cards):
            cell = pygame.Rect(box.x + 24 + index * 212, 158, 200, 74)
            ui.panel(screen, cell, fill=(24, 32, 40, 255), border=None, radius=10)
            ui.text(screen, label.upper(), self.font_label, ui.MUTED, center=(cell.centerx, cell.y + 15))
            ui.text(screen, value, self.font, ui.GOLD, center=(cell.centerx, cell.y + 40))
            ui.text(screen, owner[:18], self.font_label, ui.INK, center=(cell.centerx, cell.y + 61))

        rows = self.ranking.top(10, self.ranking_filter)
        rows = rows if isinstance(rows, list) else []
        columns = [(118, "#"), (152, "Nome"), (330, "Pontos"), (440, "Final"), (628, "Dias"), (690, "Shows"),
                   (768, "Precisão"), (868, "Combo"), (948, "Dificuldade"), (1070, "Data/hora")]
        for x, label in columns:
            ui.text(screen, label.upper(), self.font_label, ui.MUTED, topleft=(x, 246))
        if not rows:
            ui.text(screen, "Ainda não há partidas salvas. Jogue uma!", self.font, ui.INK, center=(640, 400))
        self.ranking_index = min(self.ranking_index, max(0, len(rows) - 1))
        medals = {0: ui.GOLD, 1: (200, 210, 220), 2: (214, 150, 90)}
        for index, row in enumerate(rows):
            y = 268 + index * 32
            line = pygame.Rect(box.x + 16, y - 2, box.width - 32, 30)
            mine = row.get("id") == self.last_rank_id and self.result_saved
            if index == self.ranking_index:
                ui.panel(screen, line, fill=(34, 46, 56, 255), border=ui.GOLD, radius=8)
            elif mine:
                ui.panel(screen, line, fill=(26, 44, 36, 255), border=ui.GREEN, radius=8)
            self.buttons.append((line, lambda i=index: self._select_ranking_row(i)))
            color = ui.GREEN if mine else ui.INK
            win = row.get("resultado") == "vitória"
            ending = ENDINGS.get(row.get("final"), row.get("resultado", "").title())
            values = [str(index + 1), (row.get("nome") or "")[:14] + ("  (você)" if mine else ""),
                      f"{row.get('pontuacao', 0):,}".replace(",", "."), ending, str(row.get("dias", 0)),
                      str(row.get("shows", 0)), f"{row.get('precisao', 0) * 100:.1f}%", str(row.get("combo", 0)),
                      row.get("dificuldade", ""), self._short_date(row.get("criado_em", ""))]
            for (x, _), value in zip(columns, values):
                tint = color
                if x == 118:
                    tint = medals.get(index, ui.MUTED)
                elif x == 440:
                    tint = ui.GREEN if win else ui.RED
                ui.text(screen, value, self.font_small, tint, topleft=(x, y + 3))
        # Detalhes da linha selecionada.
        if rows:
            row = rows[self.ranking_index]
            detail = (f"{row.get('nome', '')}:  cachês {ui.money(row.get('ganho', 0))}  ·  melhor bônus "
                      f"{row.get('bonus') or '-'}  ·  cobranças pagas {row.get('pagamentos', 0)}  ·  fugas "
                      f"{row.get('fugas', 0)}  ·  armadilhas {row.get('armadilhas', 0)}  ·  capangas "
                      f"{row.get('capangas', 0)}  ·  tiros {row.get('acertos', 0)}/{row.get('tiros', 0)}")
            ui.text(screen, detail, self.font_label, ui.INK, center=(640, 600))
        ui.text(screen, "Setas laterais: dificuldade   |   cima/baixo: detalhes   |   ENTER ou ESC: voltar",
                self.font_small, ui.MUTED, center=(640, 650))

    @staticmethod
    def _short_date(created):
        """'2026-11-18 20:10:03' -> '18/11 20:10' (data e hora do recorde)."""
        text = str(created)
        parts = text[:10].split("-")
        if len(parts) != 3:
            return ""
        hour = text[11:16]
        return f"{parts[2]}/{parts[1]} {hour}".strip()

    def _select_ranking_row(self, index):
        self.ranking_index = index
        self.audio.play("ui_move")

    def _draw_toast(self, screen):
        colors = {"info": ui.BLUE, "good": ui.GREEN, "bad": ui.RED, "warn": ORANGE_TEXT}
        accent = colors.get(self.toast_kind, ui.BLUE)
        lines = ui.wrap(self.toast_text, self.font_small, 560)
        line_height = self.font_small.get_height()
        width = max(self.font_small.size(line)[0] for line in lines) + 52
        height = line_height * len(lines) + 20
        surface = pygame.Surface((width, height), pygame.SRCALPHA)
        ui.panel(surface, surface.get_rect(), fill=(14, 19, 24, 238), border=accent, radius=12)
        pygame.draw.rect(surface, accent, (0, 0, 8, height), border_top_left_radius=12, border_bottom_left_radius=12)
        pygame.draw.circle(surface, accent, (24, height // 2), 5)
        for index, line in enumerate(lines):
            ui.text(surface, line, self.font_small, ui.INK, topleft=(38, 10 + index * line_height))
        elapsed = self.toast_total - self.toast_timer
        fade = min(1.0, elapsed / 0.18, self.toast_timer / 0.4)
        surface.set_alpha(round(255 * max(0.0, fade)))
        slide = round((1 - min(1.0, elapsed / 0.18)) * -12)
        top = 160 if self.state in ("playing", "chase", "shop", "sleep_confirm") else 24
        screen.blit(surface, surface.get_rect(midtop=(screen.get_width() // 2, top + slide)))

    def _draw_overlay(self, screen, alpha=190):
        overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        overlay.fill((8, 12, 15, alpha))
        screen.blit(overlay, (0, 0))

    def _panel(self, screen, rect, border=(96, 114, 126)):
        ui.panel(screen, rect, fill=(16, 22, 28, 245), border=border, radius=16, width=2)

    @staticmethod
    def _text(screen, text, font, color, topleft=None, center=None):
        if center is not None:
            return ui.text(screen, text, font, color, center=center)
        return ui.text(screen, text, font, color, topleft=topleft or (0, 0))

    def _clock_text(self):
        total_minutes = int(self.clock_minutes) % (24 * 60)
        hours = total_minutes // 60
        minutes = total_minutes % 60
        return f"{hours:02d}:{minutes:02d}"

    def _set_toast(self, message, seconds=3.5, kind="info"):
        self.toast_text = message
        self.toast_timer = seconds
        self.toast_total = seconds
        self.toast_kind = kind
