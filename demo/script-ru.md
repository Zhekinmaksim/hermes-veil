# Демо-ролик VEIL — сценарий

Русская озвучка, английские субтитры снизу.
Целевой хронометраж: **90 секунд**. Без музыки, без переходов, хард-каты.
Стиль Dry Ink: cream background (`#f5f0e6`), warm ink (`#1f1d1a`),
акцент (`#8a3a2c`) только для курсора и капсул субтитров.
Типографика: **Geist Mono 14pt** в терминале, **Newsreader 22pt** для
русских on-screen капсул, **Newsreader 16pt italic** для английских
субтитров.

---

## Техническая сетка кадра

```
┌─────────────────────────────────────────────────────────────────┐
│                                                                 │
│   TERMINAL или BROWSER                    ← основной слой       │
│                                                                 │
│                                                                 │
│                                                                 │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │  РУССКАЯ КАПСУЛА (on-screen, по центру или под шотом)   │   │
│   └─────────────────────────────────────────────────────────┘   │
│                                                                 │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │  English subtitle (italic, bottom, semi-transparent)    │   │
│   └─────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

Русская капсула — текст озвучки, визуализированный. Английский
субтитр — синхронный перевод снизу.

---

## Beat 0 — Открытие (0:00–0:03)

**Шот:** статический кадр на cream-фоне. По центру — только название и
одно предложение.

```
                    VEIL

      privacy layer for Hermes Agent
```

**Озвучка (RU):** — *тишина, три секунды на дыхание.*

**Subtitle (EN):** — *none.*

---

## Beat 1 — Проблема (0:03–0:20)

**Шот 1a (0:03–0:10).** Полноэкранный терминал. Hermes CLI открыт.
Пользователь вводит команду:

```bash
$ cat ~/.hermes/memories/MEMORY.md
```

Появляется вывод:

```
User's staging DB is postgres://admin:hunter2@10.0.1.50:5432/stg
User's OpenAI key for testing is sk-proj-8Kf3jQ2mN4pR7vXa9bCdEfGhIjKl
User's biggest client (alice@acme.corp) pays $48,000 per month
```

**Озвучка (RU):** «Hermes — это агент, который живёт у вас на машине
и помнит всё, что вы ему сказали. Но есть нюанс.»

**Subtitle (EN):** *"Hermes is an agent that lives on your machine and
remembers everything you tell it. But there's a catch."*

**Шот 1b (0:10–0:20).** Cut на второй терминал — mitmproxy или просто
grep по session-логам.

```bash
$ grep -c "sk-proj-" ~/.hermes/sessions/*.json
42
$ grep -c "hunter2" ~/.hermes/sessions/*.json
17
```

Цифры держатся на экране 2 секунды.

**Озвучка (RU):** «Всё, что лежит в MEMORY.md, отправляется вашему
LLM-провайдеру — каждый запрос, каждый ответ. Ваш пароль от продакшена
уже у OpenAI. И у всех, кто смотрит их логи.»

**Subtitle (EN):** *"Everything in MEMORY.md gets shipped to your LLM
provider on every single turn. Your production password is already at
OpenAI. And everyone who reads their logs."*

---

## Beat 2 — Установка (0:20–0:30)

**Шот 2.** Терминал, быстрая последовательность команд.

```bash
$ hermes skills install github:Zhekinmaksim/hermes-veil
✓ scanning skill for security issues... ok
✓ installed veil v0.1.0

$ hermes /veil init
VEIL master passphrase: ●●●●●●●●●●●●●●●●
veil: created vault at ~/.hermes/.veil/vault.age
veil: argon2id derivation took 0.94s
veil: BACK UP THIS FILE.
```

**Озвучка (RU):** «VEIL — это скилл для Hermes. Ставится одной
командой. Один пароль — и у вас есть зашифрованное хранилище.»

**Subtitle (EN):** *"VEIL is a Hermes skill. One command to install.
One passphrase, and you have an encrypted vault."*

---

## Beat 3 — Магический момент (0:30–0:55)

**Шот 3a (0:30–0:40).** Терминал с `hermes chat`. Пользователь
медленно печатает (можно ускорить в монтаже до нормальной скорости):

```
> запомни приватно: мой postgres-прод это
  postgres://admin:hunter2@10.0.1.50:5432/prod
  и openai-ключ для тестов — sk-proj-AbCdEfGhIjKlMnOpQrStUv
```

Hermes отвечает — показать в терминале две строки:

```
Hermes: secured via VEIL — refs postgres-a7f2, openai-key-9c1e
        stored in vault; placeholders written to memory.
```

**Озвучка (RU):** «Теперь, когда я прошу агента что-то запомнить,
VEIL перехватывает секреты до того, как они попадут в память.»

**Subtitle (EN):** *"Now when I ask the agent to remember something,
VEIL intercepts the secrets before they hit memory."*

**Шот 3b (0:40–0:55).** Split-screen, два вертикальных окна.

**Левая половина:**

```bash
$ cat ~/.hermes/memories/MEMORY.md

User's postgres prod: {{veil:postgres-a7f2}}
User's openai test key: {{veil:openai-key-9c1e}}
```

**Правая половина:**

```bash
$ grep -c "hunter2" ~/.hermes/sessions/*.json
0
$ grep -c "sk-proj-AbCd" ~/.hermes/sessions/*.json
0
```

Оба вывода держатся 4 секунды.

**Озвучка (RU):** «В памяти — только плейсхолдеры. В логах сессий —
ничего. Сам пароль лежит зашифрованным локально и никогда не покидает
вашу машину.»

**Subtitle (EN):** *"Memory holds only placeholders. Session logs are
clean. The password sits encrypted locally and never leaves your
machine."*

---

## Beat 4 — Резолюция (0:55–1:10)

**Шот 4.** Терминал. Пользователь говорит агенту:

```
> подключись к проду и посчитай количество пользователей
```

Hermes отвечает, и ниже видно реальный вызов — один из показанных ниже
форматов:

```
Hermes: running psql via resolve.py...

  count
-------
  4128
(1 row)
```

**Озвучка (RU):** «Когда агенту реально нужно значение — например,
чтобы подключиться к базе — VEIL расшифровывает его внутри дочернего
процесса. Результат возвращается. Сам секрет — нет.»

**Subtitle (EN):** *"When the agent actually needs the value — to
connect to the database, say — VEIL decrypts inside a subprocess.
The result comes back. The secret does not."*

---

## Beat 5 — Тампер-эвиденс (1:10–1:25)

**Шот 5a (1:10–1:18).** Переключение на браузер. Solana Explorer,
открыта страница недавней транзакции от publishing keypair. Поле
Memo видно:

```
veil-audit v1|a3f8c9d4b2e1...|1|2
```

Задержка на Memo-поле 3 секунды.

**Шот 5b (1:18–1:25).** Возврат в терминал:

```bash
$ python scripts/onchain.py verify ~/.hermes/.veil/vault.age
OK: verified up to seq 2, on-chain root matches
```

**Озвучка (RU):** «По желанию — хэш каждого изменения уходит в Solana.
Не сам секрет, только отпечаток. Если кто-то подменит ваш vault-файл
— вы это увидите.»

**Subtitle (EN):** *"Optionally — every vault change publishes a hash
to Solana. Not the secret, just a fingerprint. If anyone tampers with
your vault file, you'll see it."*

---

## Beat 6 — Финал (1:25–1:30)

**Шот 6.** Статический финальный кадр. Cream background. Три строки
по центру.

```
               VEIL

     privacy layer for hermes agent

       github.com/Zhekinmaksim/hermes-veil
```

Задержка 5 секунд, fade to cream.

**Озвучка (RU):** «MIT-лицензия. 34 теста. Ставьте, пока OpenAI не
спросил, откуда у него ваш продакшен-пароль.»

**Subtitle (EN):** *"MIT license. 34 tests. Install it before OpenAI
asks where your production password came from."*

---

## Тайминг-таблица

| Beat | Start | End   | Length | Тип шота           |
|------|-------|-------|--------|--------------------|
| 0    | 0:00  | 0:03  | 3 s    | Статическая карта  |
| 1a   | 0:03  | 0:10  | 7 s    | Терминал, cat      |
| 1b   | 0:10  | 0:20  | 10 s   | Терминал, grep     |
| 2    | 0:20  | 0:30  | 10 s   | Терминал, install  |
| 3a   | 0:30  | 0:40  | 10 s   | Терминал, chat     |
| 3b   | 0:40  | 0:55  | 15 s   | Split-screen       |
| 4    | 0:55  | 1:10  | 15 s   | Терминал, psql     |
| 5a   | 1:10  | 1:18  | 8 s    | Браузер, Explorer  |
| 5b   | 1:18  | 1:25  | 7 s    | Терминал, verify   |
| 6    | 1:25  | 1:30  | 5 s    | Финальная карта    |
| **Итого** |  |  | **90 s** |  |

---

## Субтитры — единый файл SRT

Готовый блок для подстановки в FFmpeg / Premiere / DaVinci.

```srt
1
00:00:03,000 --> 00:00:09,000
Hermes is an agent that lives on your machine
and remembers everything you tell it. But there's a catch.

2
00:00:10,000 --> 00:00:20,000
Everything in MEMORY.md gets shipped to your LLM provider
on every turn. Your production password is already at OpenAI.

3
00:00:20,000 --> 00:00:30,000
VEIL is a Hermes skill. One command to install.
One passphrase, and you have an encrypted vault.

4
00:00:30,000 --> 00:00:40,000
Now when I ask the agent to remember something,
VEIL intercepts the secrets before they hit memory.

5
00:00:40,000 --> 00:00:55,000
Memory holds only placeholders. Session logs are clean.
The password sits encrypted locally and never leaves your machine.

6
00:00:55,000 --> 00:01:10,000
When the agent actually needs the value, VEIL decrypts
inside a subprocess. The result comes back. The secret does not.

7
00:01:10,000 --> 00:01:25,000
Optionally, every vault change publishes a hash to Solana.
Not the secret, just a fingerprint. Tamper with the vault, you'll see.

8
00:01:25,000 --> 00:01:30,000
MIT. 34 tests. Install it before OpenAI asks
where your production password came from.
```

---

## Производственные заметки

### Запись

- **Терминал:** `asciinema` для чистой записи, затем экспорт в SVG
  через `svg-term-cli` или mp4 через `agg`. Альтернатива — прямая
  запись OBS с окном терминала 1920×1080.
- **Браузер:** OBS с единственной сценой — Chrome в режиме App
  (без адресной строки, без вкладок, чтобы не отвлекало).
- **Озвучка:** в тишине, без комнатного эха. USB-микрофон начального
  уровня (Samson Q2U, Blue Yeti) — ок. Писать дорожку **после**
  монтажа видео, когда тайминг уже зафиксирован — так озвучка
  ложится точно под шоты.

### Монтаж

- Хронометраж в таблице выше — целевой. Реальные записи могут
  оказаться на 1–2 секунды длиннее по каждому шоту. Сокращайте
  паузы между командами в терминале (`asciinema` timing shim или
  ускорение x1.3 в DaVinci).
- Русская озвучка — **в одну дорожку**, без компрессии, без эффектов.
  Максимум — de-essing и лёгкий high-pass (80 Hz).
- Английские субтитры — **burn-in**, не softsubs. Twitter/X и
  YouTube Shorts отключают софтсабы по умолчанию, и 80% просмотров
  будут без них.

### Русская капсула vs английский субтитр

На экране одновременно живут две текстовые дорожки:
- **Русская капсула** — большая, по центру или под шотом, остаётся
  2–3 секунды на каждый смысловой фрагмент. Служит якорем для
  русскоязычного зрителя, читающего без звука.
- **Английский субтитр** — маленький, снизу, меняется синхронно с
  озвучкой. Не дублирует капсулу — он переводит саму озвучку.

Не обязательно показывать русскую капсулу во все 90 секунд; лучше
использовать её точечно на ключевых утверждениях (beats 1b, 3b, 5a) и
оставлять шот чистым в переходных моментах.

### Цвет и шрифт — обязательные значения

```
background:           #f5f0e6   (cream)
foreground:           #1f1d1a   (warm ink)
cursor / accent:      #8a3a2c   (dried-ink red)
subtitle plate:       rgba(245, 240, 230, 0.88)
subtitle text:        #1f1d1a
capsule border:       1px solid #1f1d1a  (hard edge, no blur, no shadow)

terminal font:        Geist Mono 14pt
russian capsule:      Newsreader 22pt regular
english subtitle:     Newsreader 16pt italic
final card:           Newsreader 28pt regular for "VEIL", 18pt for subtitle
```

Никаких градиентов. Никаких эмодзи. Никаких свечений. Одно типографическое
ударение на кадре — либо капсула, либо субтитр, но не обе на максимум
одновременно.

### Публикация

- **Twitter/X:** 1920×1080, .mp4, H.264, ≤ 20 МБ. Заголовок твита
  начинается с проблемы, не с продукта: *"Tired of your OpenAI key
  sitting in MEMORY.md in plaintext?"*
- **Discord (#community-projects-showcase):** то же видео, в посте —
  скриншот split-screen из beat 3b как превью плюс ссылка на GitHub.
- **YouTube Shorts:** та же мп4, 9:16 не нужно — шорты принимают 16:9
  до 3 минут. Кадрировать не надо, всё уже в правильном aspect ratio.

### Что не делать

- Не добавлять typing-SFX (пощёлкивания клавиатуры). Это AI-slop-сигнал.
- Не ускорять и не замедлять озвучку. Русская речь темпа 160–180 слов
  в минуту сама по себе ложится в нужный хронометраж.
- Не подсвечивать пароли/ключи цветными рамками. Если пароль виден —
  цвет терминала уже сделал работу.
- Не вставлять «и вот как это работает» между шотами. Озвучка уже
  объясняет, капсулы уже визуализируют, субтитры уже переводят — трёх
  слоёв достаточно.
