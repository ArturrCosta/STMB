# Song to My Bills — Relatório Técnico

| | |
|---|---|
| **Trabalho** | Desenvolvimento de um Jogo 2D com PyGame |
| **Alunos** | Artur da Costa, Eduardo Machado Gil e Antônio Comin |
| **Instituição** | IFRS – Campus Farroupilha |
| **Disciplina** | Desenvolvimento de Software |
| **Professor** | Rafael Coelho |
| **Repositório** | <https://github.com/ArturrCosta/STMB> |
| **Vídeo demonstrativo** | <https://drive.google.com/file/d/1yaw-gBxm1tcJ_j8YxQUikrCXig71T3Az/view?usp=sharing> |
| **Data** | Novembro de 2026 |

---

## 1. Descrição do jogo

*Song to My Bills* é um jogo 2D com visão de cima, feito em Python com Pygame. O personagem é um músico endividado com um agiota que cobra uma parcela todas as manhãs. Para pagar, ele explora a cidade (mapa feito no Tiled), compra roupas e se apresenta em três palcos. Cada apresentação é um **minigame de ritmo de 4 pistas**. Quem não paga é **caçado** pelo agiota e por capangas, que usam busca de caminho A\* e largam armadilhas pelo caminho.

O jogo mistura três gêneros: exploração com gerenciamento de recursos (dinheiro, dívida, roupas e horário), ritmo (notas simples, simultâneas e longas, com combo e bônus) e perseguição (fugir ou enfrentar os caçadores).

## 2. Regras

**Objetivo.** Sobreviver à dívida e vencer de uma de duas formas:

1. **Fugir de trem:** comprar a passagem (R$ 2.400) e embarcar na estação.
2. **Derrubar o agiota:** comprar o revólver (R$ 4.800), acertar o agiota durante uma caçada e depois dormir em casa.

**Derrota.** Ser alcançado pelo agiota ou por um capanga durante uma caçada.

**Início.** O jogador começa com R$ 0 e uma dívida de R$ 1.000. A primeira cobrança (R$ 300) chega na manhã do dia 2. A cada dia, a dívida e a cobrança aumentam 50%.

**O dia.** Vai das 08:00 às 03:00. Cada palco tem horário de funcionamento: Feira das 08h às 18h, Barzinho das 12h às 03h e Casa de shows das 19h às 03h. Repetir o mesmo palco no mesmo dia paga 20% a menos a cada vez, com mínimo de 50% do cachê. Dormir antes da meia-noite deixa o dia seguinte **descansado** (+10% de velocidade). Quem não dorme até as 03:00 fica **cansado** (35% mais lento).

**Cobrança.** Pagar é uma escolha. A tecla **B** (ou o botão do HUD) paga adiantado a cobrança da manhã seguinte. Se o jogador dorme sem ter pago, começa uma **caçada**: na primeira falta vem só o agiota, e a cada nova falta vêm mais 2 capangas. É preciso sobreviver até o tempo da caçada acabar. Pisar numa armadilha prende o jogador por 1 segundo.

**Fases.**

| Fase | Local | Exigência | Mecânica diferente |
|---|---|---|---|
| 1 | Barzinho (Música 1) | nenhuma | Ritmo livre: errar só diminui o cachê |
| 2 | Feira musical (Música 2) | 1 peça de roupa | **Energia da plateia**: erros esvaziam a barra; se ela zerar, a plateia vaia e o show acaba sem cachê |
| 2 | Casa de shows (Música 3) | 3 peças de roupa | Mesma regra da plateia, com música e nível mais difíceis e cachê maior |

Além dos palcos, a cidade tem desafios próprios. A partir das 22:00, **assaltantes** perseguem quem está a pé e levam 40% do dinheiro (com 50% de chance de levar também uma roupa). Precisão abaixo de 65% num show pode custar uma peça de roupa.

**Loja.** Vende roupas (R$ 100 a R$ 300), o **Fusca** (R$ 900: bem mais rápido, 25% mais lento na grama e imune a assaltos), a passagem de trem e o revólver.

**Controles.**

| Tecla | Ação |
|---|---|
| WASD / setas | Andar e dirigir |
| E / Enter | Interagir, entrar e sair do Fusca |
| B | Pagar a cobrança adiantada |
| F / clique | Atirar (com o revólver) |
| D F J K | Pistas do ritmo (configuráveis em *Ajustes*) |
| Esc / P | Pausar |
| F2 | Ligar ou desligar o som |
| Mouse | Menus, botões e tiro na direção do cursor |

## 3. Requisitos do enunciado e onde estão implementados

| Requisito | Como foi atendido | Onde |
|---|---|---|
| Paradigma orientado a objetos | Classes por responsabilidade, com herança, composição e polimorfismo (seção 5) | todos os módulos |
| Teclado e/ou mouse | Teclado em todo o jogo. Mouse nos menus, botões, ficha do palco e mira do revólver | `game.py` (`handle_event`), `main.py` |
| Pelo menos 2 fases diferentes | Fase 1 sem plateia. Fase 2 com energia da plateia (pode reprovar o show) e exigência de roupas | `config.py` (`VENUES`), `rhythm.py` |
| Níveis de dificuldade | Fácil, Normal e Difícil alteram velocidade, quantidade de inimigos/obstáculos e tempo limite (seção 8) | `config.py` (`DIFFICULTIES`) |
| Pontuação por desempenho | Notas acertadas, combo, cachê, inimigos derrubados e bônus de vitória (seção 7) | `game.py`, `game_chase.py`, `rhythm.py` |
| Banco de dados | SQLite com nome, pontuação, dificuldade, data/hora e estatísticas | `ranking.py` |
| Tela de ranking | Top 10, filtro por dificuldade, recordes, detalhes da partida e destaque da posição | `game_view.py` (`_draw_ranking`) |
| `error.log` | Falhas de assets, exceções e acessos inválidos ao banco (seção 9) | `log_setup.py` e módulos que carregam recursos |
| Menu inicial | Continuar, Novo jogo, Dificuldade, Ranking, Como jogar, Ajustes, Sair | `game.py` (`_build_menu`) |
| Feedback visual | HUD com relógio, dinheiro, dívida, próxima cobrança, pontos e fase. Contagem regressiva da caçada, energia da plateia, combo e barra de atordoamento | `game_view.py` |
| *Opcional:* sons e música | Efeitos, som ambiente de dia e de noite e uma música por palco | `audio.py`, `assets/` |
| *Opcional:* animações | Personagem animado em 4 direções, partículas, textos de combo e poeira do carro | `player.py`, `game_view.py`, `car.py` |
| *Opcional:* save | Salvamento automático em JSON e opção *Continuar* | `savegame.py` |
| *Opcional:* IA simples | A\* para agiota, capangas, moradores e assaltantes, com papéis diferentes na caçada | `navigation.py`, `npc.py`, `game_chase.py` |
| *Opcional:* power-ups | Fusca, revólver, roupas e dia descansado | `game_city.py`, `game_chase.py` |

## 4. Organização do código

```
STMB/
├── main.py         janela, loop principal e erro na inicialização
├── config.py       constantes: locais, itens, dificuldades, horários, ajuda
├── game.py         Game: estados, eventos, menus, ritmo, ajustes, save, fim
├── game_city.py    CityMixin: cidade, Fusca, assaltantes, loja, cobrança, dias
├── game_chase.py   ChaseMixin: caçada (IA), armadilhas e revólver
├── game_view.py    ViewMixin: desenho de todas as telas
├── rhythm.py       beatmaps, julgamento, combo, bônus e plateia
├── player.py       jogador (sprite animado)
├── npc.py          moradores, assaltantes, agiota e capangas
├── car.py          Fusca
├── combat.py       projéteis e inimigos derrubados
├── traps.py        armadilhas
├── navigation.py   grade de navegação e A*
├── tiled_map.py    mapa do Tiled: colisão, chão e pré-renderização
├── camera.py       câmera que segue o jogador
├── ranking.py      ranking em SQLite
├── savegame.py     salvar e carregar a partida (JSON)
├── audio.py        efeitos sonoros e som ambiente
├── ui.py           fontes, painéis, barras e textos
├── log_setup.py    logs/game.log e logs/error.log
├── assets/         imagens, mapas, músicas, efeitos e fontes
├── tests/          109 testes automatizados (unittest)
├── tools/          geradores de fases, efeitos sonoros e prédios
└── docs/           relatório e diagramas
```

A classe `Game` concentra o estado da partida. Para que nenhum arquivo ficasse enorme, os métodos foram divididos por responsabilidade em três **mixins**, cada um num arquivo: `CityMixin`, `ChaseMixin` e `ViewMixin`. A `Game` herda deles (`class Game(CityMixin, ChaseMixin, ViewMixin)`). As regras numéricas ficam em `config.py`, separadas da lógica. Assim, equilibrar o jogo não exige mexer no código.

## 5. Diagrama de classes

O diagrama foi dividido em duas partes para ficar legível: a estrutura geral (a classe `Game` e o que ela compõe) e a hierarquia dos personagens. As duas versões também estão em imagem: [`diagrama_classes.png`](diagrama_classes.png) e [`diagrama_personagens.png`](diagrama_personagens.png).

**5.1 Estrutura geral**

```mermaid
classDiagram
    direction LR
    class CityMixin {
        <<mixin>>
        _move_player(dt)
        _interact()
        _buy_selected_item()
        _pay_now()
        _advance_day()
    }
    class ChaseMixin {
        <<mixin>>
        _start_chase()
        _update_chase(dt)
        _update_traps(dt)
        _shoot()
        _resolve_chase()
    }
    class ViewMixin {
        <<mixin>>
        draw(screen)
        _draw_hud(screen)
        _draw_menu(screen)
        _draw_ranking(screen)
        _draw_rhythm(screen)
    }
    class Game {
        +state
        +difficulty
        +money
        +debt
        +score
        +handle_event(event)
        +update(dt)
        +draw(screen)
        +on_quit()
    }
    class TiledMap {
        +solid_rects
        +is_grass_at(pos)
        +is_ground_cell(cx, cy)
        +draw(screen, camera)
    }
    class Camera {
        +update(player)
        +apply(rect)
    }
    class NavGrid {
        +find_path(start, goal)
        +random_free_point()
        +nearest_free(cell)
    }
    class Ranking {
        +save(...)
        +top(limit, difficulty)
        +position(id)
        +records(difficulty)
    }
    class AudioManager {
        +play(name)
        +set_ambient(name)
        +toggle_mute()
    }
    class RhythmSession {
        +combo
        +crowd
        +accuracy
        +key_down(lane)
        +key_up(lane)
        +update()
        +bonus()
    }
    class Player {
        ver 5.2
    }
    class Walker {
        ver 5.2
    }
    class Car {
        +position
        +velocity
        +update(dt, direction, obstacles)
        +draw(screen, camera)
    }
    class Trap {
        +armed()
        +triggers(body)
        +update(dt)
    }
    class Bullet {
        +update(dt, walls)
        +hits(hitbox)
    }
    class Fallen {
        +update(dt)
        +done()
    }

    CityMixin <|-- Game
    ChaseMixin <|-- Game
    ViewMixin <|-- Game
    Game *-- TiledMap
    Game *-- Camera
    Game *-- NavGrid
    Game *-- Ranking
    Game *-- AudioManager
    Game --> RhythmSession : durante o show
    Game *-- Player
    Game o-- Walker : moradores, assaltantes e caçadores
    Game o-- Car
    Game o-- Trap
    Game o-- Bullet
    Game o-- Fallen
```

**5.2 Personagens**

```mermaid
classDiagram
    direction TB
    class Sprite {
        <<pygame>>
    }
    class Player {
        +position
        +hitbox
        +base_speed
        +update(dt, obstacles)
        +stun(seconds)
        +reset_position(pos)
    }
    class Walker {
        +position
        +speed
        +path
        +set_goal(goal)
        +update(dt, blockers)
        +draw(screen, camera)
        #_draw_body()
    }
    class NPC {
        +update(dt, blockers)
        #_draw_body()
    }
    class Mugger {
        +chasing
        +update(dt, blockers, player_position)
        #_draw_body()
    }
    class Agiota {
        +role
        +update(dt, blockers, target)
        #_draw_body()
    }
    class Capanga {
        #_draw_body()
    }
    class NavGrid {
        +find_path(start, goal)
    }
    class TiledMap {
        +solid_rects
    }

    Sprite <|-- Player
    Walker <|-- NPC
    Walker <|-- Agiota
    NPC <|-- Mugger
    Agiota <|-- Capanga
    Walker --> NavGrid : busca de caminho
    NavGrid ..> TiledMap : lê obstáculos
```

**Conceitos de orientação a objetos usados:**

- **Herança:** `NPC` e `Agiota` herdam de `Walker` (movimento por caminho A\*, colisão e desenho). `Capanga` herda de `Agiota` e `Mugger` herda de `NPC`. `Player` herda de `pygame.sprite.Sprite`. `Game` herda dos três mixins.
- **Polimorfismo:** `Walker.draw()` chama `_draw_body()`, que cada subclasse redefine (agiota de gravata e chapéu, capanga de óculos escuros, assaltante de capuz e máscara). O `Game` ordena todos os personagens por profundidade e desenha cada um do mesmo jeito. `Agiota.update()` e `Mugger.update()` redefinem a decisão de para onde ir.
- **Encapsulamento:** `RhythmSession` guarda o relógio, o julgamento, o combo e a plateia, e só expõe `key_down`, `key_up`, `update`, `accuracy` e `bonus`. `NavGrid` esconde o A\*. `Ranking` esconde o SQL.
- **Composição:** `Game` é composta por mapa, câmera, grade de navegação, ranking, áudio e jogador, e agrega listas de moradores, caçadores, armadilhas e projéteis.

## 6. Banco de dados e estrutura do ranking

O ranking usa **SQLite** (biblioteca padrão do Python). O arquivo `data/ranking.db` é criado automaticamente por `ranking.py` na primeira execução.

```sql
CREATE TABLE ranking (                      -- PRAGMA user_version = 2
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT    NOT NULL,           -- nome do jogador (até 16 caracteres)
    pontuacao   INTEGER NOT NULL,
    dias        INTEGER NOT NULL,           -- dias sobrevividos
    dificuldade TEXT    NOT NULL,           -- Fácil | Normal | Difícil
    resultado   TEXT    NOT NULL,           -- vitória | derrota
    final       TEXT    NOT NULL,           -- trem | agiota | pego | capanga
    shows INTEGER, ganho INTEGER, precisao REAL, combo INTEGER, bonus TEXT,
    pagamentos INTEGER, fugas INTEGER, armadilhas INTEGER, assaltos INTEGER,
    capangas INTEGER, agiota INTEGER, tiros INTEGER, acertos INTEGER,
    criado_em   TEXT    NOT NULL            -- data/hora local do recorde
);
```

Os quatro campos exigidos (nome, pontuação, dificuldade e data/hora) são `nome`, `pontuacao`, `dificuldade` e `criado_em`. As demais colunas guardam as estatísticas mostradas na tela de ranking.

**Operações da classe `Ranking`:**

- `save()` insere a partida com consulta parametrizada (`?`), o que impede SQL injection. A data/hora vem de `datetime('now', 'localtime')`. O nome tem os espaços normalizados (vazio vira "Jogador"). O método devolve o `id` da linha, usado para destacar a partida na tela.
- `top(limite, dificuldade)` devolve as melhores partidas ordenadas por `pontuacao DESC, dias DESC, id ASC`, com filtro opcional por dificuldade.
- `position(id)` calcula a colocação da partida recém-salva.
- `records()` devolve os recordes: total de partidas e vitórias, maior pontuação, melhor precisão, maior combo e mais dias.
- Cada operação abre e fecha a conexão num gerenciador de contexto, que confirma a transação ou a desfaz em caso de erro.
- Qualquer `sqlite3.Error` é registrada em `logs/error.log` como "Tentativa inválida de acesso ao banco de dados" e o jogo continua sem ranking em vez de travar.
- Um banco da versão 1, sem as estatísticas, é recriado na primeira abertura.

**Tela de ranking:** mostra as 10 melhores partidas (posição, nome, pontos, final, dias, shows, precisão, combo, dificuldade e data/hora). As setas laterais filtram por dificuldade e as setas para cima e para baixo mostram os detalhes da partida. No alto ficam os recordes. A partida que acabou de ser salva aparece destacada, com a sua colocação.

## 7. Sistema de pontuação

| Origem | Pontos |
|---|---|
| Notas do show | Cada nota vale de 320 (Perfect) a 50 (Meh) e 0 (Miss), multiplicada pelo combo atual: 2x com 25 acertos seguidos, 3x com 50 e 4x com 100. Entra 1/10 do total na pontuação |
| Cachê recebido | 1/10 do cachê. Cachê = valor do palco × multiplicador da dificuldade × precisão² × desconto por repetição × bônus de fim de música (até ×4, de "Afinado" a "PERFEITO!") |
| Inimigos derrubados | Agiota +2.000, capanga +250, assaltante +80 |
| Bônus de vitória | 300 + 20 × (30 − dia) + dinheiro restante ÷ 10. Vencer mais cedo e com mais dinheiro rende mais |

Um show em que a plateia vaia não dá pontos nem cachê. A pontuação premia principalmente o **desempenho musical**: uma partida longa, com muitos shows bem tocados, pode superar uma vitória rápida. Essa foi uma escolha de projeto, já que o ritmo é o núcleo do jogo. O dinheiro obtido com o código de demonstração não conta para o bônus de vitória.

## 8. Níveis de dificuldade

Escolhidos no menu (opção *Dificuldade*, setas laterais ou teclas 1, 2 e 3). Os valores estão em `config.py` (`DIFFICULTIES`):

| Efeito | Fácil | Normal | Difícil |
|---|---|---|---|
| **Velocidade:** jogador a pé | 236 px/s | 225 px/s | 218 px/s |
| **Velocidade:** agiota (capangas: 84–97% dele) | 120 px/s | 148 px/s | 172 px/s |
| **Velocidade:** assaltantes correndo | 120 px/s | 140 px/s | 160 px/s |
| **Quantidade:** moradores (obstáculos) | 6 | 9 | 13 |
| **Quantidade:** assaltantes à noite | 2 | 3 | 4 |
| **Quantidade:** armadilhas (uma por caçador a cada) | 2,6 s | 2,0 s | 1,6 s |
| **Tempo limite** da caçada | 24 s | 20 s | 16 s |
| Nível das fases rítmicas (de 5) | 1–3 | 2–4 | 3–5 |
| Multiplicador do cachê | 0,85 | 1,00 | 1,25 |

## 9. Logs

`log_setup.py` cria dois arquivos em `logs/` (com rotação a cada 500 KB):

- **`logs/game.log`**: tudo o que acontece, a partir do nível INFO. Inclui início e fim do jogo, nova partida, compras, apresentações (precisão, pontos e cachê), cobranças, caçadas, assaltos e o ranking salvo.
- **`logs/error.log`**: apenas problemas, a partir do nível WARNING:
  - **falhas de carregamento de assets:** mapa ou sprite do jogador (`game.py`, `main.py`), sons (`audio.py`), fontes (`ui.py`), músicas e beatmaps (`game.py`, `rhythm.py`) e pré-renderização do mapa (`tiled_map.py`);
  - **exceções durante a execução:** `logging.exception` nos pontos críticos (início do show, música indisponível, loop principal). Além disso, `sys.excepthook` registra qualquer exceção não tratada;
  - **tentativas inválidas de acesso ao banco:** todas as operações de `ranking.py`;
  - save corrompido, ajustes que não puderam ser gravados e cobranças não pagas (WARNING).

Exemplos de linhas registradas:

```
2026-11-17 23:43:27 [ERROR] root: Falha ao iniciar apresentação: Unknown WAVE format
2026-11-18 21:19:24 [WARNING] root: Cobrança de R$ 300 não paga no dia 2 (cobrança perdida nº 1)
[ERROR] root: Tentativa inválida de acesso ao banco de dados (criar tabela de ranking): file is not a database
```

Quando um som ou uma fonte falta, o jogo continua sem aquele recurso. Quando falta o mapa ou o sprite do jogador, o jogo encerra com uma mensagem clara e o erro registrado, sem travar.

## 10. Dificuldades encontradas e soluções

| Problema | Solução |
|---|---|
| Músicas de formatos e durações diferentes (um MP3 salvo como `.wav` gerava "Unknown WAVE format") | A duração é lida pelo conteúdo (módulo `wave` e, se falhar, `pygame.mixer`) e comparada ao JSON com tolerância. As músicas foram convertidas para WAV PCM |
| Criar fases rítmicas para cada música é trabalhoso | `tools/make_beatmap.py` estima BPM e batidas, mede a energia por faixa de frequência e gera 5 níveis validados. `tools/record_chart.py` grava fases tocando junto com a música |
| Notas sem relação com a música | Um diagnóstico mediu até 35% de notas sem ataque real por perto. O gerador passou a exigir um pico de ataque a até 45 ms, e agora são 0–3% |
| Notas "fora do tempo" (o atraso do áudio varia por computador) | Calibração automática: o jogo toca batidas, mede o atraso dos toques (mediana) e compensa. O relógio também é corrigido pela posição real da música |
| Agiota preso atrás de prédios | A\* sobre uma grade de 32 px, com rota refeita a cada 0,35 s |
| Perseguidores andando "em bolo" | Papéis diferentes por caçador (direto, cerco pelos lados, interceptação e corte de caminho) e separação entre eles. Em simulação, a menor distância entre caçadores após 12 s subiu de 2 px para 144 px |
| Jogador preso por um morador | Moradores sobrepostos ao jogador deixam de ser obstáculo |
| Colisão com prédios rotacionados no Tiled | Cálculo do retângulo do objeto considerando a rotação. Células sem chão viram parede |
| Mapa quebrava em outro computador (tileset em pasta externa) | Imagens movidas para `assets/images/buildings/` e um teste automático confere os caminhos |
| Jogo não abria quando iniciado de outra pasta | `main.py` muda para a pasta do projeto antes de carregar mapa, dados e logs |
| Desempenho (4.800 células desenhadas por quadro) | O mapa é pré-renderizado uma vez e cada quadro só copia a área visível |
| Classe `Game` muito grande | Constantes movidas para `config.py` e métodos divididos em mixins por responsabilidade (cidade, caçada e renderização) |
| Testes dependiam das configurações salvas do jogador | Testes isolados, com configurações, save e ranking temporários |

## 11. Testes automatizados

São 109 testes com `unittest`, rodados com SDL "dummy" (sem abrir janela):

```
python -m unittest discover -s tests
```

| Arquivo | O que verifica |
|---|---|
| `test_rhythm.py` | Janelas de julgamento, notas simultâneas e longas, combo, bônus, cachê e sincronia do áudio |
| `test_assets.py` | Todas as músicas em todos os níveis e os caminhos dos tilesets |
| `test_navigation.py` | A\* contornando paredes e células bloqueadas |
| `test_ranking.py` | Salvar, ordenar, posição, recordes e banco corrompido sem travar |
| `test_game_rhythm.py` | Integração: menu, palcos, plateia, cobrança, caçada, armadilhas, Fusca, loja, tiros, save e ranking |

## 12. Manual de execução (resumo)

O passo a passo completo está no `README.md`. É preciso Python 3.10 a 3.13, 64 bits (recomendado: 3.13). O pygame 2.6.1 não tem instalador pronto para o Python 3.14.

**Windows (PowerShell):**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

## 13. Limitações e melhorias futuras

- A classe `Game` ainda guarda muito estado compartilhado entre os mixins. Uma evolução seria transformar cada tela (menu, loja, show, ranking) numa classe de cena própria.
- As músicas são curtas (30 a 37 s). Novas faixas podem ser adicionadas com `tools/make_beatmap.py`.
- Os moradores são desenhados por código. Poderiam ganhar sprites próprios.

## 14. Créditos

- **Programação, game design e mapa (Tiled):** Artur da Costa, Eduardo Machado Gil e Antônio Comin.
- **Fonte Poppins:** The Poppins Project Authors (Indian Type Foundry), licença SIL Open Font License (`assets/fonts/OFL.txt`).
- **Música 1 e Música 2:** Antônio Comin.
- **Música 3:** faixa sintetizada por código em `tools/generate_demo.py`.
- **Efeitos sonoros e sons ambiente:** sintetizados por `tools/make_sfx.py`.
- **Casas, trem e texturas de grama e asfalto:** desenhados por Artur da Costa.
- **Personagem (sprite sheet):** gerado com o ChatGPT (OpenAI).
- **Casa de shows, barzinho, casa do jogador, loja, feira, Fusca e revólver:** desenhados por código (`tools/make_buildings.py`, `car.py` e `combat.py`), com auxílio do Claude (Anthropic).
