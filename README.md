# Letra Viva

Cadastro único de louvores com duas visões: o **modo músico**, com letra e cifras para quem toca, e o **modo público**, só com a letra, no telão e no celular, sincronizado em tempo real. O público entra por link ou QR Code, sem login e sem coleta de dados.

Projeto desenvolvido para a **Mocidade Espírita do CEMFS** (Centro Espírita Manoel Felipe Santiago), em Belo Horizonte (MG).

![Painel do grupo de música](docs/telas/painel.png)

## Problema

Todo o repertório da Mocidade (cerca de 100 louvores) fica num único PDF antigo de 220 páginas, com letra e cifra misturadas. Esse mesmo PDF é projetado no telão, e o público, que vai de 14 a 52 anos, tem dificuldade de acompanhar a letra no meio das cifras.

## Solução e diferencial

Cada louvor é cadastrado **uma vez**, em formato ChordPro simplificado (`[G]Sigo o [D]caminho`), e aparece de dois jeitos:

| Modo músico (notebook do grupo) | Modo público (telão e celular) |
|---|---|
| Letra com cifras posicionadas acima | Só a letra, sem cifras |
| "Louvor X de Y · Parte A de B" | Fundo escuro, fonte grande |
| Botões Voltar/Próximo e atalhos de teclado | Atualiza sozinho a cada 2 segundos |
| Exige login | Sem login, por link ou QR Code |

Quando o músico clica em "Próximo", a letra muda no telão e nos celulares.

| Modo músico | Modo público no telão | Modo público no celular |
|---|---|---|
| ![Modo músico](docs/telas/modo_musico.png) | ![Telão](docs/telas/modo_publico_telao.png) | ![Celular](docs/telas/modo_publico_celular.png) |

## Funcionalidades

| ID | Requisito | Onde |
|---|---|---|
| RF01 | Cadastrar e editar louvor. Título duplicado (sem diferenciar maiúsculas) é recusado com mensagem orientando a editar o existente. Louvores são inativados, nunca excluídos. | `/louvores/novo/`, `/louvores/<id>/editar/` |
| RF02 | Buscar louvores ativos por título ou trecho da letra, ignorando maiúsculas, acentos e cifras. | Painel (`/`) |
| RF03 | Comando `importar_pdf`: extrai títulos, autores e cifras do PDF, não cria duplicados e marca `revisar` quando a extração é duvidosa. | `python manage.py importar_pdf` |
| RF04 | Criar encontro e montar a sequência: adicionar, subir, descer e remover itens. Só louvores ativos. | Painel |
| RF05 | Modo músico com letra e cifras, posição na sequência, Voltar/Próximo (POST + CSRF) e atalhos (→ ou espaço avança, ← volta). | `/encontros/<id>/musico/` |
| RF06 | Modo público só com a letra da parte atual, atualizado por HTMX a cada 2s. Mostra "Encontro encerrado" ao fim. | `/p/<codigo>/` |
| — | No modo público, a pessoa escolhe entre **Acompanhar o telão** (padrão) e **Navegar sozinho**: o polling pausa e ela percorre a sequência no próprio celular (Anterior/Próxima parte e lista de louvores), sem login e sem mudar nada no servidor. A escolha fica no `sessionStorage`. | `/p/<codigo>/` |
| RF07 | QR Code (PNG gerado no servidor) apontando para o modo público, exibido no modo músico. | `/encontros/<id>/qrcode.png` |
| RF08 | Duplicar a sequência de um encontro anterior para uma nova data. | `/encontros/<id>/duplicar/` |

## Stack

| Item | Versão | Uso |
|---|---|---|
| Python | 3.12 | runtime |
| Django | 5.2 LTS | MVT, ORM, autenticação, admin, formulários |
| HTMX | 2.0 (arquivo local em `static/`) | polling do modo público, busca e prévia |
| Bootstrap | 5.3 (arquivo local em `static/`) | layout responsivo |
| qrcode | 8.x | QR Code do modo público |
| PyMuPDF | 1.28 | importação do PDF |
| Gunicorn + WhiteNoise | atuais | produção e arquivos estáticos |
| Banco | SQLite (desenvolvimento) e PostgreSQL (produção, via `DATABASE_URL`) | |

As versões exatas estão fixadas em [requirements.txt](requirements.txt).

## Arquitetura

Monolito em camadas no padrão **MVT** do Django, com um único app, `louvores`:

```
Navegador (músico)            Navegador (público, sem login)
      │  HTML + POST/CSRF              │  GET a cada 2s (HTMX)
      ▼                                ▼
┌──────────────────────────────────────────────────────┐
│ Middleware: segurança, sessão, CSRF, login           │
│ obrigatório, Content-Security-Policy                 │
├──────────────────────────────────────────────────────┤
│ Views (louvores/views/)                              │
│   auth · painel · louvores · encontros · exibicao    │
│   · publico                                          │
├──────────────────────────────────────────────────────┤
│ Serviços e regras                                    │
│   servicos.py  (busca, sequência, duplicação)        │
│   cifras.py    (ChordPro: cifras e partes)           │
│   importacao.py (PDF -> ChordPro, PyMuPDF)           │
├──────────────────────────────────────────────────────┤
│ Models (ORM): Louvor · Encontro · ItemSequencia      │
├──────────────────────────────────────────────────────┤
│ Banco: SQLite (dev) / PostgreSQL (prod)              │
└──────────────────────────────────────────────────────┘
Templates (templates/) com autoescape · Estáticos via WhiteNoise
```

## Modelo de dados

```
User (django.contrib.auth)
  │ 1
  │ criado_por (PROTECT)
  ▼ N
Encontro ───────────────┐ item_atual (SET_NULL)
  data, titulo,         │
  codigo_publico (único),│
  parte_atual,          │
  encerrado_em          │
  │ 1                   │
  │ itens (CASCADE)     │
  ▼ N                   │
ItemSequencia ◄─────────┘
  ordem > 0, única por encontro
  │ N
  │ louvor (PROTECT)
  ▼ 1
Louvor
  titulo (único sem diferenciar maiúsculas, indexado),
  autor, conteudo (ChordPro), ativo, revisar
```

- **Louvor.conteudo:** cifras entre colchetes no meio da letra; partes separadas por linha em branco. Os métodos `partes()`, `parte_publica(i)` (sem cifras) e `parte_musico(i)` (pares linha de cifras / linha de letra) alimentam as duas visões.
- **Encontro:** `avancar()` e `voltar()` respeitam os limites da sequência e passam para a parte 0 do próximo louvor ao fim de cada um. `encerrado_em` diferencia exibição "não iniciada" de "encerrada".

## Como rodar localmente

Pré-requisito: Python 3.12.

```bash
git clone https://github.com/DanGuilger/letra-viva.git
cd letra-viva

python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate

pip install -r requirements.txt

cp .env.example .env          # Windows: copy .env.example .env
# Edite o .env e coloque uma SECRET_KEY própria (veja o comando dentro do arquivo).

python manage.py migrate
python manage.py createsuperuser
python manage.py loaddata demo   # seed fictício: 5 louvores e 1 encontro
python manage.py runserver
```

Acesse http://127.0.0.1:8000, entre com o usuário criado e clique em **Iniciar exibição**. O link do modo público aparece na tela do músico, ao lado do QR Code.

O seed (`louvores/fixtures/demo.json`) tem só letras inventadas e uma conta de demonstração inativa, sem senha utilizável, que serve apenas de autora do encontro de exemplo.

## Como importar o PDF

```bash
python manage.py importar_pdf caminho/do/repertorio.pdf
python manage.py importar_pdf caminho/do/repertorio.pdf --simular   # só mostra, não grava
```

O PDF real não vai para o repositório: as letras têm direitos autorais e o repositório é público. Importe-o só no banco de cada instalação. Para testar, use os PDFs fictícios `docs/exemplo_repertorio.pdf` e `docs/exemplo_repertorio_indice.pdf`, gerados por `python scripts/gerar_pdf_exemplo.py`:

```bash
python manage.py importar_pdf docs/exemplo_repertorio.pdf
```

O comando reconhece dois layouts.

**PDF com índice** (como a pasta da Mocidade, exportada de slides). A página 1 tem um índice com um link para a página inicial de cada música:
- cada música ocupa as páginas até o início da próxima, e **cada página vira uma parte**;
- o título é localizado na página pelo texto do índice, inclusive quando está em duas linhas ou com as palavras em outra ordem, e o autor é a linha logo abaixo;
- rodapés como "1a parte", "2ª parte", "Última parte" e o botão "Índice" são ignorados;
- links quebrados no índice são resolvidos procurando o título nas páginas;
- as cifras ficam numa linha própria, alinhadas com espaços, e são encaixadas na letra pela posição de cada caractere.

O exemplo fictício deste layout é o `docs/exemplo_repertorio_indice.pdf`.

**PDF corrido** (sem índice):
- **Título:** linha com fonte bem maior que a do corpo. A numeração do início ("12 - ") é removida.
- **Autor:** linha logo abaixo do título no formato `Autor: Fulano`.
- **Cifras:** uma linha formada só por acordes (G, Em, C#m7, F/A...) é encaixada na letra da linha de baixo pela posição horizontal de cada caractere, virando `[G]Sigo o [D]caminho`.
- **Partes:** espaço vertical maior que o normal, ou mudança de página.
- **Ignora** capa, números de página e títulos que já existem, inclusive repetidos no próprio PDF.
- **Marca `revisar`** (etiqueta "Importado do PDF – revisar" no painel) quando a letra fica curta demais, há caracteres ilegíveis, cifra e letra misturadas na mesma linha ou cifra fora da letra. O motivo aparece no relatório.

## Como rodar os testes

```bash
python manage.py test
```

São 65 testes, organizados no pacote `louvores/tests/` com um módulo por camada (`test_cifras`, `test_seguranca`, `test_louvores`, `test_encontros`, `test_acessibilidade` e `test_seed`) e uma base comum em `base.py`. Eles cobrem: remoção de cifras e divisão em partes, título duplicado, ordem única por encontro, `avancar()`/`voltar()` nos limites, todas as views protegidas, POST sem CSRF, modo público sem login e sem `[`, XSS escapado nos dois modos, busca com `' OR 1=1 --`, bloqueio de login e o cache compartilhado em produção, importação do PDF, duplicação de sequência, acessibilidade dos formulários e o seed.

Para conferir a configuração de produção:

```bash
DEBUG=False SECRET_KEY=<chave> ALLOWED_HOSTS=seu.dominio python manage.py check --deploy
```

O único aviso restante é o `security.W021` (HSTS preload). É uma escolha opcional, que pode ser ligada com `SECURE_HSTS_PRELOAD=True` quando o domínio for definitivo.

## Segurança

- **Autenticação:** só o grupo de música tem conta (`django.contrib.auth`, senhas com PBKDF2). Todas as views exigem login (`LoginRequiredMiddleware`), exceto o login e o modo público.
- **Validadores de senha** do Django ativos, com mínimo de 8 caracteres.
- **Bloqueio de login:** após 5 tentativas erradas, bloqueio de 15 minutos por usuário **e** por IP, usando o cache do Django. A mensagem de erro é genérica ("Usuário ou senha inválidos.") e não revela se o usuário existe. Em produção (`DEBUG=False`) o padrão é o cache em banco (`DatabaseCache`, tabela `letraviva_cache`), compartilhado entre os processos do Gunicorn, para que tentativas distribuídas entre eles também sejam contadas. O cache em memória fica para desenvolvimento ou quando `CACHE_BACKEND=locmem` é definido explicitamente.
- **Sessão:** expira após 8h de inatividade (`SESSION_COOKIE_AGE` e `SESSION_SAVE_EVERY_REQUEST`). O logout é por POST e invalida a sessão.
- **OWASP:**
  - só ORM, sem SQL bruto;
  - templates com autoescape, sem `|safe` (um teste garante isso);
  - Content-Security-Policy própria (`default-src 'self'`, sem script ou estilo inline);
  - alterações só por POST com CSRF;
  - modo público somente leitura (GET) e com código aleatório (`secrets.token_urlsafe`);
  - páginas 403, 404 e 500 genéricas.
- **Produção (`DEBUG=False`):** `ALLOWED_HOSTS` por variável de ambiente, `SECURE_SSL_REDIRECT`, HSTS, cookies `Secure`, `HttpOnly` e `SameSite=Lax`.
- **Segredos:** o `.env` está no `.gitignore`; o repositório só tem o `.env.example`.

Variáveis de ambiente: `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DATABASE_URL`, além das opcionais `CACHE_BACKEND` (`db` ou `locmem`; padrão `db` em produção e `locmem` em desenvolvimento), `SECURE_HSTS_SECONDS`, `SECURE_HSTS_PRELOAD` e `BEHIND_PROXY`.

Exemplo de comandos para produção:

```bash
python manage.py collectstatic --noinput
python manage.py migrate
python manage.py createcachetable   # tabela do cache do bloqueio de login
gunicorn config.wsgi --config gunicorn.conf.py
```

O `createcachetable` precisa rodar depois do `migrate` em toda implantação nova. Sem a tabela, o login falha em produção.

### Carga no plano gratuito do Render

Teste de carga em produção (40 celulares no modo público, 2 rajadas de 4 logins e avanços de letra por 2 minutos): antes, 81% dos pedidos do modo público deram 502; depois, nenhum erro, com o `/saude/` respondendo em no máximo 2,6 s.

O `gunicorn.conf.py` usa workers com threads (`gthread`, 2 processos × 8 threads). Com workers síncronos, poucos pedidos lentos ocupavam todos os processos (cada pedido espera o banco, e cada login gasta ~3 s de CPU). O `/saude/`, que o Render consulta com limite de 5 s, ficava na fila, e o Render tirava o serviço do ar (502). Com threads, o `/saude/` continua respondendo enquanto há logins e polling em andamento.

- **`/saude/`:** faz só um `SELECT 1`, com `connect_timeout` de 3 s. O cabeçalho `Server-Timing: db;dur=…` mostra a ida e volta até o banco.
- **Modo público:** o fragmento da letra fica 1,5 s em cache na memória de cada processo. Muitos celulares geram cerca de uma consulta ao banco por ciclo, não uma por celular, e o servidor continua respondendo 204 quando nada mudou.
- **Login:** o hash da senha continua o PBKDF2 do Django (mesmo formato e mesmas iterações), mas roda numa thread própria com prioridade mínima de CPU (`nice 19`), um hash por vez em cada processo (`louvores/senhas.py`). Com vários músicos entrando juntos, o login demora mais, mas o `/saude/` e o modo público continuam rápidos.
- **Ajuste sem deploy:** as variáveis `GUNICORN_WORKERS` e `GUNICORN_THREADS` mudam os valores do `gunicorn.conf.py`.

## Acessibilidade

- **Modo público:**
  - branco `#FFFFFF` sobre `#0D1117` (contraste de 18,9:1);
  - fonte de no mínimo 48px em tela larga e 20px no celular, com `clamp()`;
  - sem rolagem horizontal com zoom de 200%;
  - "Parte X de Y" em texto;
  - região `aria-live`. O polling só troca o conteúdo quando a letra muda (o servidor responde 204 quando nada mudou), para o leitor de tela não repetir a mesma estrofe.
- **Modo músico:**
  - Voltar/Próximo com 64px de altura e demais botões com pelo menos 44x44px;
  - atalhos de teclado indicados na tela;
  - item atual marcado com ícone e a palavra "Agora", não só com cor.
- **Foco visível:** contorno amarelo de 3px com anel escuro, visível sobre fundos claros e escuros.
- **Formulários:**
  - `<label for>` em todos os campos;
  - erros em texto junto ao campo, com ícone, cor e a palavra "Erro:", ligados por `aria-describedby` e `aria-invalid`;
  - o foco vai para o primeiro campo com erro;
  - sucesso com ícone, cor e a palavra "Sucesso:".
- **Contraste e estrutura:** cores de texto com pelo menos 7:1, `lang="pt-BR"` e link "Pular para o conteúdo".

## Protótipo

As telas implementadas seguem o protótipo entregue:

| Painel | Exibição | Cadastro de louvor |
|---|---|---|
| ![Protótipo do painel](docs/prototipo/painel.png) | ![Protótipo da exibição](docs/prototipo/exibicao.png) | ![Protótipo do cadastro](docs/prototipo/cadastro.png) |

## Próximos passos (fora do escopo do MVP)

- Transposição de tom no modo músico.
- Atualização instantânea por WebSocket ou SSE no lugar do polling.
- Retomar o polling no modo público se o encontro for reaberto (hoje, quem está na tela de "Encontro encerrado" precisa recarregar a página).
- Edição em lote dos louvores marcados para revisão após a importação.
