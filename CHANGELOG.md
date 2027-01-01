# Histórico de versões

## Integração — deposição física, perfil e área de tela

- Adiciona a deposição gradual baseada na posição real da fiandeira e impede saltos de trechos
  intermediários ao avançar ou recolher seda.
- Adiciona a vista lateral nas bordas, com transição de entrada e meia-volta gradual.
- Adiciona ajuste de área por monitor, com arraste, salvar/cancelar e persistência via QSettings.
- Adiciona testes isolados para deposição, vista de perfil e limites da área.


Resumo do que mudou em cada versão (mais recente primeiro).


## v14 — casulo de FIOS REAIS de captura (Web.make_prey_cocoon)

- O casulo é feito de nós e fios de verdade da teia (kind "cocoon" + Fiber.prey): laços presos ao fio
  onde a presa está (junções), anel e travessas que mantêm o corpo (escoras que resistem à compressão)
  e voltas de seda. A aranha os lança em sequência (~7 s) e a presa some sob a seda.
- Pendurado, ele pesa e balança de verdade (massa nos nós do anel). Feito de seda "de captura":
  não é pisável nem gruda mariposas, e não conta como dano da teia.
- Depois de comido o casulo NÃO desaparece: fica MURCHO (os fios do corpo encurtam, cor acinzentada,
  rugas). A aranha então corta os laços um a um (o lado da teia fica limpo, o fio cortado estala) e o
  casulo cai. Só some depois de sair da margem da tela (mesma regra dos fios soltos da teia).
- Presa pousada na borda (sem fios por perto) usa o casulo desenhado e também cai da tela.

## v13 — casulo melhorado

- Visual orgânico: fuso levemente assimétrico, sombra suave, bandas de seda cruzadas em ângulos
  variados, fios longitudinais, volume da presa marcando a seda, caudas presas ao fio e leve balanço.
- O casulo PESA na teia (Web.hanging): a mariposa presa, o embrulho e o casulo puxam o fio e a teia
  cede e balança; ao ser consumido, ela volta.
- A aranha VOLTA para comer: 12 s depois do casulo pronto ele vira alvo de caça; ela vai pelos fios,
  se alimenta ~9 s (o casulo encolhe) e se for interrompida o resto fica. Se ela não vem, o casulo seca
  e se desfaz sozinho (35-70 s).
- Correção: no modo realista a aranha ficava em "real_idle" enquanto enrolava (phase_to sobrescrevia
  o estado); agora ela realmente trabalha a seda com as patas dianteiras.

## v12 — a presa vira CASULO (em vez de sumir)

- Ao alcançar a mariposa, a aranha para no fio, lança seda (fios visíveis até a presa) e as patas
  dianteiras trabalham; a mariposa luta cada vez mais devagar enquanto a seda a cobre (~7 s).
- Pronto o casulo, ele fica pendurado no fio como estoque (35-70 s) e depois é consumido
  (encolhe e some em ~5 s). Se o fio do casulo se rompe, ele cai e desaparece.
- Mariposa já embrulhada não é mais alvo de caça. Funciona nos modos normal e realista.

## v11 — a mosca virou MARIPOSA (sprite sheet em assets/moth/)

- Moth: voa de forma errática (revoada), pousa nas bordas (pouso -> repouso -> decolagem),
  percebe a aranha (alerta e foge), se enrola em fios da teia (animação de debater-se,
  balança a teia) e, se ninguém vier em ~26 s, se solta e ROMPE o fio.
- Caça: a cognição propõe HUNT_FLY/HUNT_MOTH para presas alcançáveis (rota real por fio/borda no
  modo realista); a aranha chega, a mariposa morre (animação de desaparecer) e a aranha se
  alimenta (fadiga cai, memória de caça aprende).
- As mariposas aparecem quando você fica ausente (>= 60 s) e se dispersam quando volta; menu da
  bandeja / botão direito: "Soltar uma mariposa" (aparece na hora, para testar).
- Sem a pasta assets/moth/ ou sem o pacote desk_spider/, o recurso simplesmente não é ativado.

## v10 — camada cognitiva (ChatGPT) integrada e refinada sobre a v9

- Pacote desk_spider/ (percepção, memória, motivação, decisão): propõe intenções;
  este arquivo continua dono de movimento, física, teia e captura do cursor.
  Sem a pasta desk_spider/, o script roda com o sorteio antigo (fallback).
- Integrada também ao MODO REALISTA (cognitive_leisure em RealMotion.choose_plan):
  dormir, observar o cursor (acompanha com o olhar), explorar (ponte/novo apoio) e fugir.
- Feedback de resultados (sucesso/interrompido por ameaça/expirado): é isso que faz a
  memória aprender cautela, curiosidade, exploração e locais de descanso.
- Ajustes no pacote: fadiga (explora quando descansada, descansa quando cansada),
  habituação (traços voltam ao neutro; cautela satura suavemente) e sinal de teia por
  fração de fios quebrados, não "teia inteira danificada".
- Inatividade global (mouse+teclado) via GetLastInputInfo no Windows.

## v9 — teias mais suaves e realistas (sobre a v8)

- Geometria orgânica: raios com espaçamento irregular (±20%) e espiral com
  espaçamento levemente ondulado; cada teia é única.
- Ordem de tecelagem alternada (Van der Corput): 0, N/2, N/4, 3N/4... cada raio
  novo cai no maior vão, equilibrando a tensão e reduzindo a caminhada.
- Movimento mais suave: Web.DAMPING 3 -> 5, Web.SPEED_LIMIT 500 -> 260 e menor
  impulso ao concluir cada fio.
- Desenho: seda frouxa cai em parábola (folga vira flecha), espessura por função
  (quadro > raios > apoio > espiral), brilho suave com luz no canto superior
  esquerdo, nós de cola nos cruzamentos e gotículas irregulares e estáveis.
- Inspeção: além das âncoras, dobra fios do quadro muito esticados (máx. 8).

## v8 — revisão sobre a v6 (+ análise do patch v7)

- Corrige o travamento nos cantos: a margem do corpo (v4) impedia chegar a menos
  de 26 px do ponto exato do canto, e o código exigia isso para soltar o fio.
  Agora a chegada considera a margem (walk_distance) + antitravamento integrado
  (Spider.watchdog: limpa rota -> abandona plano -> sai do canto).
- Captura do mouse colado nas bordas: o alvo dentro da faixa da margem agora é
  tratado como alcançável (RealMotion.body_point).
- Pêndulo de verdade (PendulumState agora move a aranha, com impulso por energia).
- O fio de segurança (dragline) segura a queda e vira pêndulo; ela sobe de volta.
  Fios de segurança nunca servem de apoio (antes ela podia "andar" neles).
- Carga do mouse: vale para a teia em que ela está, rompe só fios locais (com
  chicote) e solta o mouse; interrupção não trava mais o rearme.
- Patas só pousam em seda ou borda reais (foot_support/leg_target); sem apoio ao
  alcance a pata fica procurando. Corpo preso ao fio (hold) e apoio mais justo.
- Poses: de lado/andando na borda encostada nela; pendurada ao lado do fio.
- Inspeção da estrutura: dobra o fio de âncora mais esticado (ANCHOR_STRAIN).
