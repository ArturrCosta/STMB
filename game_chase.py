"""Caçada do agiota e dos capangas, armadilhas e combate com o revólver.

`ChaseMixin` é uma das partes da classe `Game` (ver game.py).
"""

import logging
import math
import random

import pygame

from combat import SHOT_COOLDOWN, Bullet, Fallen
from config import DIFFICULTIES, HENCHMEN_PER_MISS, VIEW_SIZE
from npc import Agiota, Capanga
from traps import TRAP_MAX, TRAP_SAFE_DISTANCE, TRAP_SPACING, TRAP_STUN, Trap


class ChaseMixin:
    """Caçada (IA dos perseguidores), armadilhas, tiros e o fim da perseguição."""

    def _hunter_spawns(self, count):
        """Cantos (e meios das bordas) do mapa, do mais longe para o mais perto do jogador."""
        w, h = self.tiled_map.width, self.tiled_map.height
        spots = [(60, 60), (w - 60, 60), (60, h - 60), (w - 60, h - 60),
                 (w / 2, 60), (w / 2, h - 60), (60, h / 2), (w - 60, h / 2)]
        spots.sort(key=lambda spot: -math.dist(spot, self.player.rect.center))
        points = []
        for index in range(count):
            corner = spots[index % len(spots)]
            point = (self.nav.random_free_point(near=corner, radius_cells=8)
                     or self.nav.random_free_point(near=corner, radius_cells=20)
                     or self.nav.random_free_point(near=self.player.rect.center, min_distance=300)
                     or corner)
            points.append(point)
        return points

    def _start_chase(self):
        """Cobrança perdida: o agiota (e, a partir da 2ª falta, capangas) caçam o jogador."""
        settings = DIFFICULTIES[self.difficulty]
        self.chase_window = settings["chase_window"]
        self.chase_timer = self.chase_window
        henchmen = HENCHMEN_PER_MISS * max(0, self.missed_payments - 1)
        spawns = self._hunter_spawns(1 + henchmen)
        self.hunters = [Agiota(spawns[0], settings["agiota_speed"], self.nav, role="direct")]
        # Metade dos capangas mira à frente do jogador (onde ele vai estar), não onde ele está.
        roles = (("intercept", 1), ("cutoff", 1), ("flank", 1), ("intercept", -1), ("flank", -1), ("cutoff", -1))
        for index, point in enumerate(spawns[1:]):
            role, side = roles[index % len(roles)]
            speed = settings["agiota_speed"] * random.uniform(0.84, 0.97)
            self.hunters.append(Capanga(point, speed, self.nav, role=role, side=side))
        self._body_prev = pygame.Vector2(self._body().center)
        self._body_velocity = pygame.Vector2()
        self.traps = []
        for hunter in self.hunters:
            hunter.set_goal(self._body().center)
            hunter.trap_timer = random.uniform(1.0, 2.0)  # primeiras armadilhas desencontradas
        self.state = "chase"
        self.stats["chases"] += 1
        self.audio.play("alarm")
        who = "o agiota" if not henchmen else f"o agiota e {henchmen} capangas"
        armed = " Você está armado: F ou clique para atirar." if self._armed() else ""
        self._set_toast(f"Cobrança não paga! {who.capitalize()} estão atrás de você. "
                        f"Sobreviva {int(self.chase_window)}s sem ser pego!{armed}" if henchmen else
                        f"Cobrança não paga! O agiota está atrás de você. Sobreviva {int(self.chase_window)}s!{armed}",
                        seconds=5, kind="bad")
        logging.info("Caçada iniciada no dia %s (cobrança perdida nº %s, %s capangas)",
                     self.day, self.missed_payments, henchmen)

    def _hunter_target(self, hunter, player, velocity):
        """Para onde cada caçador corre, conforme o papel dele.

        Ninguém mira só onde o jogador está agora (senão todos ficam atrás dele e basta
        correr): o agiota mira um pouco à frente, os interceptadores calculam onde vão
        encontrá-lo, os de "corte" fecham o caminho bem lá na frente e os de flanco cercam
        pelos lados já adiantados.
        """
        distance = hunter.position.distance_to(player)
        moving = velocity.length_squared() > 400
        if distance < 56 or not moving:
            return pygame.Vector2(player)
        speed = max(40.0, hunter.speed)
        eta = min(1.8, distance / speed)  # quanto tempo o caçador leva até lá
        if hunter.role == "intercept":
            # Interceptação em duas passadas: onde o jogador estará quando o caçador chegar.
            guess = player + velocity * eta
            eta = min(1.8, hunter.position.distance_to(guess) / speed)
            lead = velocity * eta
            if lead.length() > 440:
                lead.scale_to_length(440)
            target = player + lead
        elif hunter.role == "cutoff":
            target = player + velocity.normalize() * min(460, 160 + distance * 0.6)
        elif hunter.role == "flank":
            toward = player - hunter.position
            side = pygame.Vector2(-toward.y, toward.x).normalize() * hunter.side * min(200, distance * 0.5)
            target = player + side + velocity * min(0.8, eta)
        else:  # "direct" (o agiota): vai no jogador, mas já mirando um pouco à frente
            target = player + velocity * min(0.45, eta)
        target.x = max(16, min(self.tiled_map.width - 16, target.x))
        target.y = max(16, min(self.tiled_map.height - 16, target.y))
        return target

    def _separate_hunters(self):
        """Empurra caçadores muito próximos para lados opostos, sem entrar em prédios."""
        for i, a in enumerate(self.hunters):
            for b in self.hunters[i + 1:]:
                offset = a.position - b.position
                distance = offset.length()
                if distance >= 34:
                    continue
                if distance < 0.01:
                    offset = pygame.Vector2(random.uniform(-1, 1), random.uniform(-1, 1))
                    distance = max(offset.length(), 0.01)
                push = offset / distance * (34 - distance) / 2
                for hunter, step in ((a, push), (b, -push)):
                    candidate = hunter.position + step
                    if self.nav.is_free(self.nav.cell_of(candidate)):
                        hunter.position.update(candidate)
                        hunter._sync_hitbox()

    def _update_chase(self, dt):
        self._update_npcs(dt)
        self._move_player(dt)
        body = self._body()
        player = pygame.Vector2(body.center)
        if dt > 0:
            measured = (player - getattr(self, "_body_prev", player)) / dt
            self._body_velocity = getattr(self, "_body_velocity", pygame.Vector2()) * 0.8 + measured * 0.2
        self._body_prev = player
        blockers = [npc.hitbox for npc in self.npcs]
        for hunter in self.hunters:
            hunter.update(dt, blockers, self._hunter_target(hunter, player, pygame.Vector2(self._body_velocity)))
        self._separate_hunters()
        self._update_combat(dt)
        if self.state != "chase":  # o agiota caiu: a caçada acabou
            return
        self._update_traps(dt, body)
        for hunter in self.hunters:
            if body.colliderect(hunter.hitbox):
                self._resolve_chase(caught=True, by=hunter)
                return
        self.chase_timer -= dt
        if self.chase_timer <= 0:
            self._resolve_chase(caught=False)

    def _update_traps(self, dt, body):
        """Cada caçador larga uma armadilha a cada `trap_interval` s; pisar numa prende por 1 s."""
        interval = DIFFICULTIES[self.difficulty]["trap_interval"]
        player = pygame.Vector2(body.center)
        for hunter in self.hunters:
            hunter.trap_timer = getattr(hunter, "trap_timer", interval) - dt
            if hunter.trap_timer > 0:
                continue
            spot = pygame.Vector2(hunter.hitbox.center)
            if (spot.distance_to(player) < TRAP_SAFE_DISTANCE
                    or any(trap.position.distance_to(spot) < TRAP_SPACING for trap in self.traps)):
                hunter.trap_timer = 0.25  # lugar ruim: tenta de novo daqui a pouco
                continue
            self.traps.append(Trap(spot))
            hunter.trap_timer = interval * random.uniform(0.85, 1.2)
        self.traps = self.traps[-TRAP_MAX:]
        for trap in self.traps:
            trap.update(dt)
        self.traps = [trap for trap in self.traps if not trap.expired]
        if self.player.stunned_timer > 0:
            return
        for trap in self.traps:
            if trap.triggers(body):
                self.traps.remove(trap)
                self._trapped()
                return

    def _trapped(self):
        self.player.stun(TRAP_STUN)
        self.stun_label = "PRESO"
        self.stats["traps"] += 1
        if self.driving and self.car is not None:
            self.car.velocity.update(0, 0)  # pneu preso: o Fusca para na hora
        self.audio.play("trap")
        self._burst_world((200, 206, 212), self._body().center)
        logging.info("Jogador caiu numa armadilha no dia %s", self.day)

    def _burst_world(self, color, point, count=14):
        """Faíscas no mapa (coordenadas do mundo), usadas pela armadilha."""
        for _ in range(count):
            angle = random.uniform(0, math.tau)
            speed = random.uniform(60, 180)
            self.world_sparks.append([point[0], point[1], math.cos(angle) * speed, math.sin(angle) * speed,
                                      0.0, random.uniform(0.25, 0.45), color])

    def _update_world_sparks(self, dt):
        for spark in self.world_sparks:
            spark[0] += spark[2] * dt
            spark[1] += spark[3] * dt
            spark[4] += dt
        self.world_sparks = [spark for spark in self.world_sparks if spark[4] < spark[5]]

    # ---- revólver
    def _armed(self):
        return "arma" in self.inventory

    def _to_world(self, screen_pos):
        zoom = getattr(self, "zoom", 1280 / VIEW_SIZE[0])
        return pygame.Vector2(self.camera.x + screen_pos[0] / zoom, self.camera.y + screen_pos[1] / zoom)

    def _gun_origin(self):
        return pygame.Vector2(self.player.hitbox.centerx, self.player.hitbox.bottom - 20)

    def _facing_vector(self):
        moving = self._input_direction()
        if moving.length_squared() > 0:
            return moving.normalize()
        return {"up": pygame.Vector2(0, -1), "down": pygame.Vector2(0, 1), "left": pygame.Vector2(-1, 0),
                "right": pygame.Vector2(1, 0)}[self.player.facing]

    def _shoot(self, target=None):
        if not self._armed() or self.state not in ("playing", "chase"):
            return False
        if self.driving:
            self._set_toast("Saia do Fusca (E) para atirar.", kind="warn")
            return False
        if self.player.stunned_timer > 0 or self.shot_cooldown > 0:
            return False
        origin = self._gun_origin()
        direction = (pygame.Vector2(target) - origin) if target is not None else self._facing_vector()
        if direction.length_squared() < 1:
            return False
        self.aim = direction.normalize()
        self.bullets.append(Bullet(origin + self.aim * 14, self.aim))
        self.shot_cooldown = SHOT_COOLDOWN
        self.stats["shots"] += 1
        self.audio.play("shot")
        self._burst_world((255, 220, 140), origin + self.aim * 16, count=6)
        return True

    def _targets(self):
        return list(self.hunters) + list(self.fleeing) + list(self.muggers)

    @staticmethod
    def _body_rect(walker):
        """Corpo inteiro (dos pés à cabeça): a hitbox de colisão é só a dos pés."""
        return pygame.Rect(walker.hitbox.centerx - 11, walker.hitbox.bottom - 46, 22, 46)

    def _update_combat(self, dt):
        self.shot_cooldown = max(0.0, self.shot_cooldown - dt)
        if self._input_direction().length_squared() > 0:
            self.aim = self._input_direction().normalize()
        walls = self.tiled_map.solid_rects
        for bullet in self.bullets:
            impact = bullet.update(dt, walls)
            if impact is not None:
                self._burst_world((180, 184, 190), impact, count=5)
                continue
            if not bullet.alive:
                continue
            for target in self._targets():
                if self._body_rect(target).collidepoint(round(bullet.position.x), round(bullet.position.y)):
                    bullet.alive = False
                    self._shot_down(target)
                    break
        self.bullets = [bullet for bullet in self.bullets if bullet.alive]
        for body in self.fallen:
            body.update(dt)
        self.fallen = [body for body in self.fallen if not body.done]
        self._update_fleeing(dt)
        self._update_world_sparks(dt)
        if self.banner:
            self.banner["age"] += dt
            if self.banner["age"] > 3.2:
                self.banner = None

    def _shot_down(self, target):
        self.stats["hits"] += 1
        self.fallen.append(Fallen(target))
        self._burst_world((220, 60, 50), target.hitbox.center, count=16)
        for group in (self.hunters, self.fleeing, self.muggers):
            if target in group:
                group.remove(target)
        if isinstance(target, Capanga):
            self.stats["capangas"] += 1
            self.score += 250
            self.audio.play("caught", 0.7)
            self._set_toast("Capanga derrubado! +250 pontos.", seconds=2.5, kind="good")
        elif isinstance(target, Agiota):
            self._agiota_down()
        else:
            self.stats["muggers"] += 1
            self.score += 80
            self.audio.play("caught", 0.6)
            self._set_toast("Assaltante derrubado! +80 pontos.", seconds=2.5, kind="good")
        logging.info("Tiro acertou: %s", type(target).__name__)

    def _agiota_down(self):
        self.agiota_dead = True
        self.stats["agiota"] = 1
        self.score += 2000
        self.debt = 0
        self.paid_next = False
        corners = [(48, 48), (self.tiled_map.width - 48, 48), (48, self.tiled_map.height - 48),
                   (self.tiled_map.width - 48, self.tiled_map.height - 48)]
        player = pygame.Vector2(self.player.hitbox.center)
        for hunter in self.hunters:  # os capangas largam tudo e correm para o canto mais longe
            hunter.flee_goal = max(corners, key=lambda corner: player.distance_to(corner))
            hunter.flee_timer = 9.0
            hunter.speed *= 1.15
            hunter.set_goal(hunter.flee_goal)
            self.fleeing.append(hunter)
        self.hunters = []
        self.traps = []
        if self.state == "chase":
            self.state = "playing"
        self.audio.play("win")
        self._add_world_banner("AGIOTA DERRUBADO!")
        self._set_toast("Você derrubou o agiota! Os capangas fugiram e a dívida acabou. Durma em casa para encerrar "
                        "com vitória, pegue o trem ou continue tocando para somar pontos.", seconds=8, kind="good")
        logging.info("Agiota derrubado no dia %s", self.day)
        self._autosave()

    def _update_fleeing(self, dt):
        for hunter in self.fleeing:
            hunter.flee_timer -= dt
            hunter.update(dt, [], hunter.flee_goal)
        self.fleeing = [hunter for hunter in self.fleeing
                        if hunter.flee_timer > 0 and hunter.position.distance_to(hunter.flee_goal) > 48]

    def _add_world_banner(self, text):
        self.banner = {"text": text, "age": 0.0}

    def _resolve_chase(self, caught, by=None):
        self.hunters = []
        self.traps = []
        self.world_sparks = []
        if caught:
            who = "um capanga do agiota" if isinstance(by, Capanga) else "o agiota"
            self.audio.play("caught")
            logging.info("Jogador pego por %s no dia %s", who, self.day)
            self._finish_game("derrota", f"Você foi pego por {who} no dia {self.day}.",
                              ending="capanga" if isinstance(by, Capanga) else "pego")
            return
        self.stats["escapes"] += 1
        self.audio.play("escape")
        self._set_toast("Você despistou a cobrança por hoje! Mas a dívida continua crescendo.", seconds=4, kind="good")
        logging.info("Jogador escapou da caçada no dia %s", self.day)
        self.state = "playing"
