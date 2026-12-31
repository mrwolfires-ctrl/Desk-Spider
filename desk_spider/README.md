# Desk Spider — camada cognitiva

Camada de inteligência comportamental para ser usada junto ao Desk Spider original.
Ela propõe intenções; o aplicativo hospedeiro continua responsável por movimento,
física, animação, cursor e tecelagem.

## O que foi corrigido

- Memória espacial conta entrada em uma célula, não cada frame parado.
- Cautela aprende por evento de ameaça, com detecção de borda e cooldown.
- Interrupções só ensinam cautela quando a causa é explicitamente `threat`.
- Ameaça lembrada modula cautela, mas não dispara fuga sem estímulo atual.
- Exploração procura células locais, válidas e alcançáveis pelo filtro do hospedeiro.
- Proximidade de cursor/mosca não é tratada como rota viável: é necessário fornecer
  `route_checker` baseado na navegação real.
- Ausência da ponte de teia significa estado desconhecido, nunca teia perfeita.
- Mudança de alvo reinicia a execução mesmo quando o tipo de intenção é igual.
- Ausência da API de teia retorna falha, não sucesso fictício.
- O gerenciador de moscas limita a quantidade por janela, espaça surgimentos e
  mantém snapshots durante a dispersão.

## Integração no Desk Spider v9

O arquivo `desk_spider_atualizado_2-v9.py` importa este pacote e usa
`CognitiveAdvisor` somente para escolher o próximo comportamento quando a aranha
está livre e ociosa. A execução continua usando os estados nativos (`curious`,
`wander`, `rest_go` etc.). A camada cognitiva não modifica fibras, nós, rotas,
física ou locomoção.

No Windows, `GetLastInputInfo` fornece o tempo desde a última entrada global,
incluindo teclado e mouse. Em outros sistemas, o fallback é o timestamp de mouse
já usado pelo projeto.

O parâmetro `sound_level` aceita um nível normalizado de áudio processado, mas a
integração atual envia `0.0`: não abre microfone, não captura áudio e não instala
um monitor de som. Para usar som como atividade, o host precisa fornecer esse
sinal explicitamente.

## Moscas

`FliesManager` está corrigido e testado, mas não é ativado no v9 porque a versão
original ainda não possui entidade visual/renderização nem uma ponte de captura
de moscas. Ele só deve ser ligado quando essa camada visual e o comportamento de
caça estiverem prontos. A janela de 60 segundos apenas permite o aparecimento;
não força a aranha a caçar.

## Testes

Executar a partir da pasta do pacote:

```bash
python -m unittest discover -s tests -v
```
