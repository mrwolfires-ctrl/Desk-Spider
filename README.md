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

## Princípios de realismo

A fidelidade física e comportamental tem prioridade sobre o desempenho. A aranha deve parecer um
animal construindo uma teia, não uma animação que apenas desenha uma teia pronta.

- **Tecelagem gradual:** a seda deve ser depositada pelo movimento real da fiandeira, aos poucos e com
  cuidado. Cada fio precisa respeitar a superfície, os obstáculos, o contato, a ancoragem e a tensão.
  A construção não deve ser acelerada artificialmente nem substituída por segmentos visuais pré-definidos.
- **Apoios válidos:** no modo realista, uma pata só pode ser considerada apoiada quando existe contato
  físico válido com uma superfície, um fio ou um ponto de ancoragem que realmente a sustente. Nunca deve
  haver apoio em um ponto sem suporte.
- **Movimento limitado pelos apoios:** o corpo não pode avançar além do alcance e da capacidade de
  sustentação das patas atualmente apoiadas. Se não houver apoio suficiente para continuar, a aranha
  deve reposicionar as patas em pontos válidos antes de avançar.
- **Integridade da física:** mudanças na tecelagem devem preservar e respeitar os sistemas de apoio das
  patas, locomoção, solver físico, tensão dos fios e ancoragens. A deposição de seda deve ceder quando a
  fiandeira não puder alcançar o ponto de trabalho sem violar essas condições.
- **Qualidade acima de desempenho:** quando houver conflito entre otimização e fidelidade física ou
  comportamental, priorizar a fidelidade.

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

Os testes ficam exclusivamente em `tests/`. Para executar a suíte de integração com Qt sem abrir janelas:

```bash
QT_QPA_PLATFORM=offscreen python -m pytest tests
```

Também é possível executar os testes unitários de cognição e os testes headless separadamente:

```bash
python -m unittest tests.test_cognition -v
python -m unittest tests.test_headless -v
```

## Sprites

Para refazer os quadros a partir de um novo sprite sheet:

```bash
pip install -r requirements-tools.txt
python tools/extract_moth_sprites.py assets/moth/sprite_sheet_rascunho.png assets/moth
```
