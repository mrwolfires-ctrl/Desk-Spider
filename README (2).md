# Desk Spider

Uma aranha-papa-mosca que vive na sua tela: anda pelas bordas e pela própria teia, tece uma teia física no
canto do monitor, puxa o cursor quando o mouse fica parado e caça mariposas, envolvendo-as em casulos.
Feita em Python com PySide6 (janelas transparentes que deixam o clique passar).

## Rodar

```bash
pip install -r requirements.txt
python desk_spider_app.py            # 1 aranha
python desk_spider_app.py 2 0.4      # 2 aranhas, menores (tamanho de 0.3 a 1.5)
```

Botão direito na aranha ou o ícone da bandeja abrem o menu (nova aranha, soltar uma mariposa, excluir,
configurações, modo de edição). Funciona melhor no Windows; as mariposas aparecem quando você fica ausente
(1 min sem usar o PC no Windows; em outros sistemas, sem mexer o mouse) e o menu tem "Soltar uma mariposa".

## O que ela faz

- **Modo realista:** ela só anda agarrada a fios, cordas e bordas; as patas só pousam em seda ou borda reais.
  Atravessa vãos com pêndulo, tem fio de segurança que segura a queda e só carrega o mouse em teias ancoradas
  em 3 pontos.
- **Teia:** física de verdade (nós, fios elásticos, gravidade). Tecida em ordem alternada dos raios, com espiral
  de captura, gotículas, nós de cola; é reparada e reforçada nos pontos mais esticados.
- **Mouse:** com o mouse parado por 10 s, ela vai até o cursor e o arrasta para a teia.
- **Cognição:** uma camada separada decide o tempo livre (dormir, observar o cursor, explorar, fugir, caçar),
  aprende com o resultado (cautela, curiosidade, fadiga) e se habitua com o tempo.
- **Mariposas:** voam, pousam, se prendem na teia. A aranha as envolve com **fios reais de captura**, volta
  para comer (o casulo fica murcho), corta os laços e o casulo cai; só some ao sair da margem da tela.

## Estrutura

```
desk_spider_app.py      app principal (janelas, física da teia, aranha, mariposas)
desk_spider/            camada cognitiva (percepção, memória, motivação, decisão) — opcional
assets/moth/            sprites da mariposa: frames/*.png + atlas.json (+ o sprite sheet original)
tools/                  extract_moth_sprites.py — recorta o sprite sheet em quadros
tests/                  testes unitários (cognição) e de integração sem interface
CHANGELOG.md            histórico das versões
```

Principais peças de `desk_spider_app.py`:

| Peça | Função |
|---|---|
| `Web` | teia física: nós (`SilkNode`), fios (`Fiber`), construção, reparo, carga, casulos de presa (`PreyWrap`) |
| `Grip` / `GripGraph` / `Probe` | pontos de apoio (borda, fio, corda) e rotas entre eles |
| `RealMotion` | modo realista: caminhar por apoios, queda, pêndulo (`PendulumState`), fio de segurança, captura do mouse |
| `Spider` | comportamento, pernas com cinemática inversa, integração com a cognição |
| `Moth` / `MothSprites` | presa: voo, pouso, presa na teia, casulo |

A pasta `desk_spider/` e a pasta `assets/moth/` são opcionais: sem elas o app roda sem cognição/mariposas.
Não renomeie o app para `desk_spider.py` (conflita com o pacote).

## Testes

```bash
python -m unittest tests.test_cognition -v   # rápido, não precisa de interface
python -m unittest tests.test_headless -v    # integração com Qt offscreen (~90 s): teia, captura do mouse, patas, mariposa
python -m unittest discover -s tests         # tudo
```

## Sprites

Para refazer os quadros a partir de um novo sprite sheet:

```bash
pip install -r requirements-tools.txt
python tools/extract_moth_sprites.py assets/moth/sprite_sheet_rascunho.png assets/moth
```
