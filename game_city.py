"""Exploração da cidade: moradores, movimento, Fusca, assaltantes, loja, cobrança e virada do dia.

`CityMixin` é uma das partes da classe `Game` (ver game.py). Os métodos usam o estado criado
em `Game.__init__` (jogador, mapa, NPCs, dinheiro, inventário...).
"""

import logging
import math
import random

import pygame

import ui
from car import Car
from config import (CHEAT_CODE, CHEAT_MONEY, CLOTHING_KEYS, DIFFICULTIES, ITEMS, LATE_HOUR, NIGHT_DANGER, REST_BEFORE,
                    ROBBERY_CLOTHES_CHANCE, ROBBERY_SHARE, VENUES, ZONES)
from npc import NPC, Mugger


class CityMixin:
    """Regras da cidade: andar, dirigir, comprar, pagar a cobrança e passar o dia."""

    # ------------------------------------------------------------------
    # NPCs e agiota
    # ------------------------------------------------------------------
    def _spawn_npcs(self):
        """Cria os moradores que passeiam pela cidade; a quantidade varia com a dificuldade."""
        palette = [
            (214, 197, 150), (176, 196, 214), (196, 176, 214),
            (176, 214, 186), (214, 176, 176), (214, 214, 150),
        ]
        count = DIFFICULTIES[self.difficulty]["npc_count"]
        self.npcs = []
        for index in range(count):
            point = self.nav.random_free_point(near=self.player.rect.center, min_distance=140)
            if point is None:
                break
            self.npcs.append(NPC(point, random.uniform(55, 85), self.nav, palette[index % len(palette)]))

    def _body(self):
        """Hitbox de quem está no mapa: o Fusca (dirigindo) ou o personagem a pé."""
        return self.car.hitbox if self.driving and self.car is not None else self.player.hitbox

    def _npc_blockers(self, npc):
        """O que bloqueia um morador: o jogador e os outros moradores."""
        others = [other.hitbox for other in self.npcs if other is not npc]
        return others + [self._body()]

    def _input_direction(self):
        keys = pygame.key.get_pressed()
        direction = pygame.Vector2(
            (keys[pygame.K_d] or keys[pygame.K_RIGHT]) - (keys[pygame.K_a] or keys[pygame.K_LEFT]),
            (keys[pygame.K_s] or keys[pygame.K_DOWN]) - (keys[pygame.K_w] or keys[pygame.K_UP]),
        )
        return direction

    def _move_player(self, dt):
        obstacles = self.tiled_map.solid_rects + self._npc_obstacles()
        if self.driving and self.car is not None:
            on_grass = self.tiled_map.is_grass_at(self.car.position)
            steering = self._input_direction() if self.player.stunned_timer <= 0 else pygame.Vector2()
            self.car.update(dt, steering, obstacles,
                            self.tiled_map.width, self.tiled_map.height, on_grass)
            self.player.reset_position((round(self.car.position.x), round(self.car.position.y) - 15))
            self.player.stunned_timer = max(0.0, self.player.stunned_timer - dt)
        else:
            on_grass = self.tiled_map.is_grass_at(self.player.rect.center)
            self.player.tired = self.tired_day
            self.player.rested = self.rested_day
            self.player.update(dt, obstacles, self.tiled_map.width, self.tiled_map.height, on_grass=on_grass)
        self.camera.update(self.player)

    def _rescue_from_walls(self):
        """Saves de antes de o vazio virar parede podem deixar o jogador (ou o Fusca) dentro de um bloco."""
        walls = self.tiled_map.solid_rects
        if any(self.player.hitbox.colliderect(wall) for wall in walls):
            cell = self.nav.nearest_free(self.nav.cell_of(self.player.hitbox.center), max_radius=12)
            if cell is not None:
                self._place_player_feet(self.nav.center_of(cell))
                logging.info("Jogador estava dentro de uma parede; movido para %s", cell)
        if self.car is not None:
            if any(self.car.hitbox.colliderect(wall) for wall in walls):
                cell = self.nav.nearest_free(self.nav.cell_of(self.car.position), max_radius=12)
                if cell is not None:
                    self.car.position.update(self.nav.center_of(cell))
                    self.car.velocity.update(0, 0)
                    self.car._sync_hitbox()
                    logging.info("Fusca estava dentro de uma parede; movido para %s", cell)

    # ---- Fusca
    def _spawn_car_near_shop(self):
        shop = next(zone for zone in ZONES if zone["id"] == "shop")
        # Fora do raio de interação da loja (92 px), para o E perto do carro entrar nele e não na loja,
        # e com a lataria inteira livre (o carro é maior que a célula da grade e não pode nascer na parede).
        walls = self.tiled_map.solid_rects
        body = pygame.Rect(0, 0, Car.HITBOX_SIZE[0] + 8, Car.HITBOX_SIZE[1] + 8)

        def clear(cell):
            body.center = self.nav.center_of(cell)
            return not any(body.colliderect(wall) for wall in walls)

        shop_cell = self.nav.cell_of(shop["position"])
        for radius, min_distance in ((5, 130), (10, 110), (16, 0)):
            cells = [cell for cell in self.nav.free_cells()
                     if abs(cell[0] - shop_cell[0]) <= radius and abs(cell[1] - shop_cell[1]) <= radius
                     and math.dist(self.nav.center_of(cell), shop["position"]) >= min_distance and clear(cell)]
            if cells:
                self.car = Car(self.nav.center_of(random.choice(cells)))
                return
        self.car = Car(shop["position"])

    def _car_nearby(self):
        return (self.car is not None and not self.driving
                and self.car.position.distance_to(self.player.hitbox.center) <= 48)

    def _enter_car(self):
        self.driving = True
        self.car.velocity.update(0, 0)
        self.audio.play("ui_confirm")
        logging.info("Jogador entrou no Fusca")

    def _place_player_feet(self, point):
        # Hitbox dos pés fica 39 px abaixo do topo do sprite; centraliza o sprite para os pés caírem no ponto.
        self.player.reset_position((round(point[0]), round(point[1]) - 15))

    def _exit_car(self):
        probe = pygame.Rect(0, 0, 18, 14)
        center = self.car.position
        for dx, dy in ((0, 30), (-36, 0), (36, 0), (0, -30), (-36, 28), (36, 28), (-36, -28), (36, -28), (0, 52)):
            probe.center = (round(center.x + dx), round(center.y + dy))
            inside = 0 <= probe.left and probe.right <= self.tiled_map.width and 0 <= probe.top and probe.bottom <= self.tiled_map.height
            if inside and not any(probe.colliderect(wall) for wall in self.tiled_map.solid_rects):
                self.driving = False
                self.car.velocity.update(0, 0)
                self._place_player_feet(probe.center)
                self.audio.play("ui_back")
                return True
        self.audio.play("error")
        self._set_toast("Sem espaço para sair do carro aqui.", kind="warn")
        return False

    # ---- Assaltantes da madrugada
    def _spawn_muggers(self):
        settings = DIFFICULTIES[self.difficulty]
        self.muggers = []
        for _ in range(settings["muggers"]):
            point = self.nav.random_free_point(near=self.player.rect.center, min_distance=520)
            if point is not None:
                self.muggers.append(Mugger(point, settings["mugger_speed"], self.nav))
        logging.info("Noite: %s assaltantes na cidade", len(self.muggers))

    def _update_muggers(self, dt):
        if self.clock_minutes >= NIGHT_DANGER and "muggers" not in self.reminders:
            self.reminders.add("muggers")
            self._spawn_muggers()
        if not self.muggers:
            return
        body = self._body()
        target = None if self.driving else body.center  # no carro você está a salvo
        for mugger in list(self.muggers):
            blockers = [npc.hitbox for npc in self.npcs] + [m.hitbox for m in self.muggers if m is not mugger]
            mugger.update(dt, blockers, target)
            if target is not None and mugger.hitbox.inflate(6, 6).colliderect(body) and self.player.stunned_timer <= 0:
                self._robbed(mugger)

    def _robbed(self, mugger):
        lost = int(self.money * ROBBERY_SHARE)
        self.money -= lost
        clothes = [item for item in self.inventory if ITEMS[item]["kind"] == "roupa"]
        stolen = random.choice(clothes) if clothes and random.random() < ROBBERY_CLOTHES_CHANCE else None
        if stolen:
            self.inventory.remove(stolen)
        self.player.stun(2.5)
        self.stun_label = "ASSALTADO"
        self.stats["robberies"] += 1
        self.muggers.remove(mugger)  # o assaltante foge com o que levou
        self.audio.play("caught")
        message = f"Assalto! Levaram {ui.money(lost)}"
        message += f" e o seu {ITEMS[stolen]['name'].lower()}." if stolen else "."
        self._set_toast(message + " Fique em casa à noite ou ande de Fusca.", seconds=5, kind="bad")
        logging.info("Jogador assaltado no dia %s: perdeu R$ %s%s", self.day, lost,
                     f" e {stolen}" if stolen else "")

    def _update_npcs(self, dt):
        for npc in self.npcs:
            npc.update(dt, self._npc_blockers(npc))

    def _npc_obstacles(self):
        """Hitboxes dos moradores para a colisão do jogador.

        Quem já está sobreposto ao jogador é ignorado, para que ninguém
        consiga prender o personagem encostando nele.
        """
        return [npc.hitbox for npc in self.npcs if not npc.hitbox.colliderect(self.player.hitbox)]

    def _cheat_input(self, event):
        """Guarda as últimas letras digitadas; o código secreto liga/desliga o dinheiro ilimitado."""
        char = (getattr(event, "unicode", "") or "").lower()
        if not char.isalpha():
            return
        self.cheat_buffer = (self.cheat_buffer + char)[-len(CHEAT_CODE):]
        if self.cheat_buffer != CHEAT_CODE:
            return
        self.cheat_buffer = ""
        self.cheat_money = not self.cheat_money
        if self.cheat_money:
            self.money_before_cheat = self.money
            self.money = CHEAT_MONEY
            self.audio.play("cash")
            self._set_toast("Código secreto: dinheiro ilimitado! (digite de novo para desligar)", seconds=4, kind="good")
        else:
            self.money = min(self.money, self.money_before_cheat)
            self.audio.play("ui_back")
            self._set_toast("Dinheiro ilimitado desligado.", seconds=3)
        self.stats["cheat"] = 1
        logging.info("Código secreto de dinheiro: %s", "ligado" if self.cheat_money else "desligado")

    def _next_payment(self):
        return math.ceil(self.daily_payment * 1.5)

    def _pay_now(self):
        """Paga adiantado a cobrança da manhã seguinte (tecla B ou botão no HUD)."""
        if self.agiota_dead:
            self.audio.play("error", 0.6)
            self._set_toast("O agiota não cobra mais ninguém.", kind="info")
            return False
        if self.paid_next:
            self.audio.play("error", 0.6)
            self._set_toast(f"A cobrança do dia {self.day + 1} já está paga. Pode dormir tranquilo.", kind="good")
            return False
        amount = self._next_payment()
        if self.money < amount:
            self.audio.play("error")
            self._set_toast(f"Faltam {ui.money(amount - self.money)} para pagar a cobrança de {ui.money(amount)}.",
                            kind="bad")
            return False
        self.money -= amount
        self.paid_next = True
        self.stats["payments"] += 1
        self.stats["paid_total"] += amount
        self.audio.play("spend")
        self._set_toast(f"Cobrança do dia {self.day + 1} paga ({ui.money(amount)}). O agiota não vem atrás de você.",
                        kind="good")
        logging.info("Cobrança do dia %s paga adiantada: R$ %s", self.day + 1, amount)
        self._autosave()
        return True

    def _handle_playing(self, key):
        if key == pygame.K_ESCAPE or key == pygame.K_p:
            self._pause()
        elif key == pygame.K_b:
            self._pay_now()
        elif key == pygame.K_f:
            self._shoot()
        elif key in (pygame.K_e, pygame.K_RETURN):
            if self.driving:
                self._exit_car()
                return
            zone = self._nearby_zone()
            car_distance = self.car.position.distance_to(self.player.hitbox.center) if self._car_nearby() else None
            zone_distance = pygame.Vector2(self.player.rect.center).distance_to(zone["position"]) if zone else None
            if car_distance is not None and (zone_distance is None or car_distance < zone_distance):
                self._enter_car()
            elif zone:
                self._interact(zone)
            else:
                self.audio.play("error", 0.6)
                self._set_toast("Chega mais perto de um local para interagir.")
        elif key == pygame.K_i:
            owned = [ITEMS[item]["name"] for item in self.inventory]
            self._set_toast("Inventário vazio." if not owned else "Inventário: " + ", ".join(owned))

    def _nearby_zone(self):
        player_center = pygame.Vector2(self.player.rect.center)
        available = []
        for zone in ZONES:
            distance = player_center.distance_to(zone["position"])
            if distance <= 92:
                available.append((distance, zone))
        return min(available, key=lambda result: result[0])[1] if available else None

    def _interact(self, zone):
        zone_id = zone["id"]
        if zone_id == "shop":
            self.shop_index = 0
            self.audio.play("ui_confirm")
            self.state = "shop"
        elif zone_id in VENUES:
            venue = VENUES[zone_id]
            clothing_count = sum(1 for item in self.inventory if ITEMS[item]["kind"] == "roupa")
            if clothing_count < venue["required"]:
                missing = venue["required"] - clothing_count
                self.audio.play("error")
                self._set_toast(f"Precisa de {missing} peça(s) de roupa a mais para tocar aqui. Passe na loja!", kind="warn")
                return
            self.active_venue = zone_id
            self.venue_info = self._load_venue_info(zone_id)
            self.audio.play("ui_confirm")
            self.state = "venue_info"  # a ficha abre mesmo fechado: ela mostra o horário
        elif zone_id == "home":
            self.audio.play("ui_confirm")
            self.state = "sleep_confirm"
        elif zone_id == "station":
            if "passagem" in self.inventory:
                self._finish_game("vitória", "Você embarcou no trem e deixou a cidade para trás!", ending="trem")
            else:
                self.audio.play("error")
                self._set_toast("A estação exige uma passagem de trem. Compre na loja.", kind="warn")

    def _refresh_shop_stock(self):
        # As roupas disponíveis mudam diariamente; carro e passagem ficam à venda.
        start = (self.day - 1) % len(CLOTHING_KEYS)
        clothes = [CLOTHING_KEYS[(start + i) % len(CLOTHING_KEYS)] for i in range(3)]
        self.shop_stock = clothes + ["fusca", "passagem", "arma"]

    def _handle_shop(self, key):
        if key == pygame.K_ESCAPE:
            self.audio.play("ui_back")
            self.state = "playing"
        elif key in (pygame.K_UP, pygame.K_w) and self.shop_stock:
            self.shop_index = (self.shop_index - 1) % len(self.shop_stock)
            self.audio.play("ui_move")
        elif key in (pygame.K_DOWN, pygame.K_s) and self.shop_stock:
            self.shop_index = (self.shop_index + 1) % len(self.shop_stock)
            self.audio.play("ui_move")
        elif key in (pygame.K_RETURN, pygame.K_SPACE):
            self._buy_selected_item()

    def _buy_selected_item(self):
        if not self.shop_stock:
            self.audio.play("error")
            self._set_toast("A loja está sem estoque hoje.")
            return

        item_key = self.shop_stock[self.shop_index]
        item = ITEMS[item_key]

        if item_key in self.inventory:
            self.audio.play("error")
            self._set_toast("Você já possui esse item.", kind="warn")
            return
        if self.money < item["price"]:
            self.audio.play("error")
            self._set_toast(f"Dinheiro insuficiente. Custa R$ {item['price']}.", kind="bad")
            return

        self.money -= item["price"]
        self.inventory.append(item_key)
        self.shop_stock.pop(self.shop_index)
        if self.shop_stock:
            self.shop_index %= len(self.shop_stock)
        else:
            self.shop_index = 0

        logging.info("Item comprado: %s por R$ %s", item_key, item["price"])
        self.audio.play("spend")
        if item_key == "fusca":
            self._spawn_car_near_shop()
            self._set_toast("Fusca comprado! Ele está estacionado ao lado da loja: chegue perto e aperte E.",
                            seconds=5, kind="good")
            return
        if item_key == "arma":
            self._set_toast("Revólver equipado! F atira para onde você olha; o clique atira no cursor. "
                            "Derrube o agiota numa caçada (não pague a cobrança) e os capangas fogem.",
                            seconds=7, kind="good")
            return
        self._set_toast(f"Comprou {item['name']} por {ui.money(item['price'])}.", kind="good")

    def _advance_day(self, slept, forced=False):
        if self.state == "end_name":
            return

        self.rested_day = bool(slept and self.clock_minutes < REST_BEFORE)
        self.shows_today = {}
        self.reminders = set()
        self.muggers = []
        self.day += 1
        if not self.agiota_dead:
            self.debt = math.ceil(self.debt * 1.5)
            self.daily_payment = math.ceil(self.daily_payment * 1.5)
        self.clock_minutes = 180 if forced else 8 * 60
        self.tired_day = bool(forced and not slept)
        if self.tired_day:
            self.rested_day = False
        self.player.tired = self.tired_day
        self.player.rested = self.rested_day

        self.stats["days"] = self.day
        self._refresh_shop_stock()
        if self.agiota_dead:  # sem agiota, sem cobrança: o jogo segue até dormir em casa ou pegar o trem
            self.audio.play("newday")
            self._set_toast(f"Dia {self.day}: ninguém vem cobrar. Durma em casa para encerrar a história, "
                            "pegue o trem ou continue tocando para somar pontos.", seconds=5, kind="good")
            self.state = "playing"
            self._autosave()
            return

        if not self.paid_next:
            self.missed_payments += 1
            logging.warning(
                "Cobrança de R$ %s não paga no dia %s (cobrança perdida nº %s)",
                self.daily_payment, self.day, self.missed_payments,
            )
            self._start_chase()
            return

        self.paid_next = False
        self.debt = max(0, self.debt - self.daily_payment)
        self.audio.play("newday")
        logging.info(
            "Dia %s: cobrança de R$ %s paga; dinheiro=%s; dívida=%s",
            self.day,
            self.daily_payment,
            self.money,
            self.debt,
        )

        paid = ui.money(self.daily_payment)
        if forced:
            self._set_toast(f"03:00 e você não dormiu! Dia {self.day}: o agiota levou os {paid} que você pagou, "
                            "mas hoje você está cansado e anda mais devagar.", seconds=5, kind="warn")
        elif self.rested_day:
            self._set_toast(f"Dia {self.day}: você dormiu cedo e acordou descansado (+10% de velocidade). "
                            f"O agiota recolheu os {paid}.", seconds=5, kind="good")
        else:
            self._set_toast(f"Dia {self.day}: o agiota recolheu os {paid} que você pagou.", seconds=4, kind="info")

        self.state = "playing"
        self._autosave()

    # ------------------------------------------------------------------
    # Ritmo do dia: lembretes para ir dormir
    # ------------------------------------------------------------------
    def _venues_left_today(self):
        clothes = sum(1 for item in self.inventory if ITEMS[item]["kind"] == "roupa")
        return [venue_id for venue_id, venue in VENUES.items()
                if clothes >= venue["required"] and self.clock_minutes < venue["hours"][1] * 60]

    def _should_go_home(self):
        return self.clock_minutes >= LATE_HOUR or not self._venues_left_today()

    def _update_reminders(self):
        def once(key, condition, message, kind):
            if condition and key not in self.reminders:
                self.reminders.add(key)
                self._set_toast(message, seconds=5.5, kind=kind)
                self.audio.play("ui_confirm", 0.6)

        once("nothing_left", not self._venues_left_today() and self.clock_minutes < LATE_HOUR,
             "Nenhum palco disponível pelo resto do dia. Vá dormir em casa para começar o próximo (siga a seta).",
             "info")
        once("pay", not self.agiota_dead and not self.paid_next and self.money >= self._next_payment()
             and self.clock_minutes >= 20 * 60,
             f"Você já tem os {ui.money(self._next_payment())} da cobrança: aperte B para pagar antes de dormir "
             "(ou não pague e encare o agiota).", "info")
        once("late", self.clock_minutes >= LATE_HOUR,
             "22:00: assaltantes começam a rondar a cidade! Vá para casa (siga a seta) ou ande de Fusca.", "warn")
        once("very_late", self.clock_minutes >= 25 * 60,
             "01:00: se não dormir até as 03:00, amanhã você estará cansado e mais lento!", "bad")

    def _confirm_sleep(self):
        self.audio.play("ui_confirm")
        if self.agiota_dead:
            self._finish_game("vitória", "O agiota caiu e você enfim dormiu em paz.", ending="agiota")
            return
        self._advance_day(slept=True)

    def _cancel_sleep(self):
        self.audio.play("ui_back")
        self.state = "playing"
