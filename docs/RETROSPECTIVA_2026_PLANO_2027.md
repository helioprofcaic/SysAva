# Retrospectiva 2026 e Plano 2027 — SysAva

> **Escola:** CETI Professor Florestan Fernandes
> **Curso:** Técnico Integrado em Desenvolvimento de Sistemas (DS)
> **Turmas 2026:** 2ª Série I-A e I-B (Técnico DS)
> **Documento:** retrospectiva técnica/pedagógica do ano e decisões necessárias para 2027
> **Atualizado em:** 11/12/2026
> **Status:** rascunho de decisão (a fechar no feriado)

Este documento consolida o que foi construído em 2026, o que funcionou, o que doeu, e os
quatro pontos estratégicos que devem guiar o 2027. Ele existe para **dominar o que foi
feito** e decidir com calma, não no impulso.

---

## 1. Contexto

O SysAva nasceu como portal educacional em **Streamlit** integrado ao **Supabase
(PostgreSQL)** em nuvem, rodando em ambiente local (`.sysenv`). Ao longo de 2026 virou um
**ecossistema**: portal do aluno/professor, plugins pedagógicos, apps auxiliares, bots de
automação do portal iSeduc e um **monitor de laboratório** com agentes, telas de bloqueio e
bandejas.

A operação real do ano: gerar/registrar aulas, lançar notas e recuperações, emitir fichas de
rendimento, controlar frequência, organizar o laboratório e **sincronizar tudo com o
iSeduc** — sem estourar a cota gratuita de egress do Supabase (5 GB/mês).

---

## 2. Inventário do que foi construído em 2026

### 2.1 Núcleo (Streamlit)
- `app.py` + `views/`: **login, home, aulas, fórum, quiz, avaliações, boletim, gerador de
  aulas (IA), admin, usuários, plugins, portal (iSeduc), model manager**.

### 2.2 Serviços (`services/` — 15 módulos)
- `database.py` — acesso ao Supabase (`safe_execute`, fallbacks).
- `local_cache.py` — cache SQLite local (anti-egress; TTLs por tipo de dado).
- `ai_generation.py` — geração por Gemini / DeepSeek / OpenAI / modelos locais.
- `quiz_parser.py` — parser resiliente de quizzes 4x4 (por `quiz_id`).
- `contexto_aulas.py`, `livro_caixa.py`, `drive_storage.py`, `portal_api.py`,
  `pdf_extractor.py`, `auth.py`, `audit_log.py`, `db_sqlite.py`, `code_validator.py`,
  `generate_lessons_gemini.py`.

### 2.3 Plugins pedagógicos (`data/repo/plugins/`)
- **Notas** (`student_scores.py`) — N1/N2/N3 por trimestre, composição (engajamento +
  qualitativo + frequência), importação de avaliações, fichas.
- **Atividades** (`daily_activities.py`) — pontuação por aula, blocos de 20, seminários,
  relatórios.
- **Frequência** (`student_attendance.py`).
- **Registro de Aula** (`class_registry.py`).
- **Agenda**, **Grade Semanal**, **Planos (TXT)**, **Monitor** (`lab_monitor.py`).

### 2.4 Apps auxiliares (repo aninhado `apps/`)
- **Análise de Notas** (8511) — caderno local, envio de notas, recuperações (RPT).
- **Monitor Supabase** (8503), **Planejamento/Registro** (8510),
  **Down SeducTec** (8504), **Duplicate Checker** (8502).

### 2.5 Bots iSeduc (Selenium, processo separado)
- `registrar_aulas`, `registrar_notas`, `grade_scraper`, `bot_raspagem`.
- Rotinas: lançar N1/N2/N3, recuperação (`RPT`), replicar trimestres, ler fichas/notas.

### 2.6 Monitor de laboratório
- `lab_receiver.py` (Flask no PC01) + `lab_agent.py` + **tela de bloqueio**
  (`sysava_lock.ps1`) + **bandejas** (`tray_servidor.ps1`, `tray_aluno.ps1`).
- Agenda de liberação de telas, **backup de atividades**, cluster de peers via Tailscale,
  descoberta de PC01, RA único / contas coletivas / janela EJA / PC mestre.

### 2.7 Dados e operação
- **Supabase** (nuvem) como base principal + **SQLite local** (`data/escola_ativa.db`) +
  `data/repo` (runtime) + `data/Turmas` (materiais) + `data/fichas` (fichas) +
  `data/backups`.
- **Documentação**: `docs/ISSUES_LOCAIS.md` com **220 issues (IS-001…IS-220)**, além de
  `AGENTS.md`, `docs/DATABASE_MODEL.md`, `docs/PLUGINS.md`, tutoriais etc.
- **Scripts**: ~**74** em `scripts/` (seeds, backups, bots, diagnósticos, relatórios).

### 2.8 Números do ano (do backup de fechamento)
| Item | Qtd. |
|---|---|
| Usuários (`app_users`) | 46 |
| Turmas | 2 |
| Disciplinas | 16 |
| Matrículas | 42 |
| Aulas (`lessons`) | 518 |
| Quizzes / questões | 341 / 973 |
| Avaliações / questões | 15 / 135 |
| Submissões / respostas | 388 / 3.583 |
| Frequência (`attendance`) | 3.426 |
| Registros de aula (`historico_aulas`) | 627 |
| Fórum (`forum_posts`) | 3.670 |
| Histórico do aluno (`user_history`) | 13.536 |
| Planejamento (`planejamento`) | 352 |

---

## 3. O que funcionou (manter)

- **`local_cache`**: a melhor decisão técnica do ano — segurou a cota de egress.
- **Parser de quiz resiliente** e identificação por **`quiz_id`** (evitou quizzes “colados”).
- **Bot de notas** com listas de status, piso 6 (AEE/Licença), verificação pós-escrita e
  replicação de RPT.
- **Fichas + dashboard de rendimento** (fichas → JSON → página HTML).
- **Monitor/peers/Tailscale + PC01** (opera mesmo com o notebook como secundário).
- **Backups** (limpeza de Base64, dump JSONL) e a **cultura de registrar tudo** (220 issues).
- **Separação de apps e bots** (Selenium nunca na thread do Streamlit).

## 4. O que doeu (aprender e mudar)

- **Streamlit** para operação diária: *reruns*, travamentos, UI limitada e pouca
  padronização visual. **Não serve para SEO** (SPA renderizada por JS).
- **Supabase gratuito**: 5 GB de egress; imagens Base64 no banco; `select("*")`; cache sem
  invalidação (ver IS-219).
- **Dados sensíveis na nuvem**: notas/frequência/RA de menores num terceiro — desconforto
  legítimo (LGPD).
- **iSeduc**: intermitência (turma I-B), portal sobrecarregado de manhã, dependência de
  Selenium e de navegador.
- **Fork NiceGUI** (`SysAva-nice`): banco duplicado, sem `services/`/Supabase/`local_cache`,
  chave e `storage_secret` hardcoded — virou dois sistemas, não uma evolução.
- **Complexidade acumulada**: 74 scripts + 220 issues; difícil de “ter na cabeça”.
- **Parse de fichas por coordenadas**: frágil a mudanças de layout.
- **Pendência do ano**: registrar no iSeduc **todas as aulas de Manutenção de Sistemas**.

---

## 5. Os 4 pontos estratégicos para 2027 (destaque)

### Ponto 1 — Privacidade e local-first
**Não usar Supabase de terceiros para dados de alunos.** Separar dois produtos:
- **Público (SEO):** aulas, quizzes, conteúdo, fórum público — pode ficar online.
- **Gestão (privado):** notas, frequência, alunos, monitor, bots — **local / on-premises**.

Caminhos para a gestão: **SQLite local** (simples) ou **Postgres/Supabase self-hosted no
PC01** (via Tailscale), mantendo SQL/RLS/Storage/API, mas com os dados **na sua máquina**.
A nuvem nova, se houver, fica **só com conteúdo público**.

### Ponto 2 — SEO e portal público
O **Streamlit não é portal público**. Se SEO importa (já ranqueia hoje), o site de aulas
deve ser **SSR/estático** (FastAPI + Jinja/HTMX, Astro ou Next). Isso também **separa o
“site” do “app”**: o site público é rápido e indexável; a gestão é privada.

### Ponto 3 — Framework e arquitetura
- **Não forçar o NiceGUI** se ele não agradou. Alternativas melhores para o seu caso:
  **FastAPI + HTMX/Jinja** (render no servidor, simples, ótimo SEO) ou **Django**
  (admin pronto, “baterias inclusas”). Streamlit pode ficar só como mesa de autoria interna.
- **Monólito modular + worker separado** (FastAPI + APScheduler): a UI chama os serviços de
  domínio; o worker cuida de lembretes/notificações e dispara bots.
- **Microsserviços: não agora.** Custo operacional alto (discovery, auth entre serviços,
  banco por serviço, deploy, observabilidade) sem retorno no seu porte. Se quiser o “cheiro”
  de microserviço, exponha uma **API interna** e quebre um módulo depois, quando houver
  necessidade medida.
- **Plugins como módulos** com contrato claro (`render`, `jobs`, `seed/migrations`), não
  serviços separados. **Uma única fonte de verdade** (nada de banco duplicado).

### Ponto 4 — Dominar o que foi feito em 2026
Antes de escolher stack: **mapa do sistema atual**. Entregáveis:
1. **Inventário técnico 2026** (tabelas/relações, módulos, plugins, bots, fluxos,
   egress/cache, dívidas).
2. **Retrospectiva** (este documento).
3. **Matriz de decisão 2027** (critérios × opções).
4. **Roadmap do feriado** e o **`reset_ano.py`**.

---

## 6. O que precisamos para 2027

### 6.1 Antes de apagar o Supabase (prazo: 22/12)
- **Export completo** das tabelas atuais (lessons, quizzes, forum, assessments, submissions,
  users, history…) para **JSONL/CSV** — arquivo morto 2026. Guardar **fora do repositório**
  (dados sensíveis).
- O backup local já existe: `data/backups/Florestan_2026_fechamento_*.zip`.
- Validar contagens (comparar com a seção 2.8) e testar um restore local.

### 6.2 Zerar 2027 sem perder estrutura
Separar:
- **Transacional (arquivar e zerar):** matrículas, notas, frequência, submissões, histórico,
  fóruns, atividades do monitor.
- **Conteúdo/config (manter/reaproveitar):** schema, turmas/disciplinas-modelo, aulas,
  planos, quizzes templates, config da escola, `master_config`, professores.
- **`reset_ano.py` idempotente**: exporta o ano, limpa o transacional, recria matrículas
  vazias, preserva conteúdo. (Ou projeto Supabase novo para 2027 + importação do conteúdo.)

### 6.3 Banco e buscas (o que melhorar)
- **Índices** para: RA/`user_username`, `class_id`, `subject_id`, `lesson_id`, datas,
  `assessment_id`.
- **Constraints/UNIQUE** que faltam; **chaves estrangeiras** onde possível.
- **RLS** (se self-hosted) e **views materializadas** para relatórios.
- **Auditoria** e **soft-delete**; padronizar `created_at/updated_at`.
- Reduzir `select(*)`; separar listagem leve × conteúdo pesado (egress).
- Modelo de **eventos/comunicação** (`eventos`, `templates`, `destinatarios`, `entregas`).

### 6.4 Bots iSeduc (robustez)
- Retry + **idempotência**, fila de comandos, **verificação pós-escrita**, log por aluno.
- Desacoplar do Streamlit (worker/CLI), com agendamento.
- Tratar intermitência (I-B) e portal sobrecarregado (horários).

### 6.5 Comunicação (o plugin novo)
- Worker de **notificações/lembretes** (datas de avaliação, feriados, fechamento de
  disciplina, tutoriais do SysAva).
- Canais: **mural in-app + e-mail** (já há `emails.json`), **Telegram** (bom para grupos).
- **WhatsApp**: a API oficial (Meta) **não envia para grupos** (só número/template).
  “Muse/Meta” pode ajudar em templates para individuais; para grupo, Telegram/mural.

### 6.6 Segurança e operação
- **PII local**, controle de acesso, segredos em `.env` (nunca no repo), backup offsite.
- Logs, healthchecks e alertas (o monitor já é uma base).
- **Testes + CI** para o núcleo (parser, cálculo de nota, cache, reset).

### 6.7 SEO / portal público
- Site de aulas **SSR/estático** (FastAPI+Jinja/HTMX ou Astro/Next) com URLs limpas,
  metadados, sitemap e conteúdo indexável.
- App de gestão **privado** (Tailscale/intranet).

---

## 6.8 Fonte de verdade: espelho SQLite × JSONs dos plugins (achado importante)

**As tabelas locais do `data/escola_ativa.db` NÃO são, em geral, backup/espelho dos JSONs
dos plugins.** São duas coisas diferentes:

1. **Espelho do Supabase (offline/local):** `services/database.py` escolhe o backend por
   `SYSAVA_DB_MODE` (`auto`/`online`/`local`). Quando local/offline, o mesmo
   `db.supabase.table(...)` passa a ler/escrever no **SQLite** via `services/db_sqlite.py`
   (mesmo schema da nuvem). Ou seja, o SQLite é um **espelho do schema da nuvem**, não dos
   JSONs.
2. **8 tabelas só locais** (não existem no Supabase): `aula_sequence_map`, `blocked_dates`,
   `discipline_aliases`, `grade_milestones`, `registration_queue`, `settings`,
   `turma_disciplina_config`, `user_reminders` — usadas por portal/planejamento/bots/config.
   Algumas estão vazias/legado. Só existem no SQLite (por isso só no backup local).

**Os JSONs dos plugins são outra persistência**, com sobreposição parcial:

| Dado | Onde vive hoje | Observação |
|---|---|---|
| Aulas, quizzes, avaliações, usuários, fórum, histórico | Supabase ↔ SQLite (espelho) | via `services/database.py` (`SYSAVA_DB_MODE`) |
| **Notas** (N1/N2/N3 + qualitativo) | `student_scores.json` | só JSON; `student_grades`/`qualitative_points` são **legado** (sem escritor do plugin). `grade_scraper` grava `student_grades`. |
| **Frequência** | `student_attendance.json` **+** `attendance` (Supabase **e** SQLite) | **tripla gravação** (`_write_local_attendance`): JSON + nuvem + banco local |
| Grade horária | `grade_horaria.json` | JSON do plugin Grade |
| Registro de aula | `class_registries.json` | JSON do plugin; ≠ `historico_aulas` (planejamento/portal) |

**Limpeza feita em 11/12 (IS-221):** removidas do SQLite as **3 tabelas mortas e
vazias** (`qualitative_points`, `grade_milestones`, `user_reminders`). As demais
"locais" são **usadas** — `aula_sequence_map`/`blocked_dates`/`discipline_aliases`/
`turma_disciplina_config` pelo Planejamento, `settings`/`registration_queue` pela API
local, `student_grades` pelo `grade_scraper` e `user_profiles` por
`services/database.py` — então ficam para **consolidação** em 2027, não remoção.

**Consequência para 2027:** hoje **não há fonte única de verdade** — há duplicação
(JSON + tabela) e tabelas legado. O `reset_ano.py` e o novo backend devem:
- escolher **uma** fonte por domínio (ex.: Frequência → tabela; Notas → tabela/JSON único);
- eliminar o dual/triple-write como estratégia permanente (ou torná-lo explícito e idempotente);
- remover/arquivar `student_grades`, `qualitative_points`, `grade_milestones` se não forem usados.

---

## 7. Matriz de decisão (2027)

| Critério | Supabase Cloud | Self-hosted (PC01) | SQLite local |
|---|---|---|---|
| Privacidade (PII) | ruim | **ótimo** | **ótimo** |
| Acesso remoto | ótimo | bom (Tailscale) | limitado |
| Custo/egress | limite 5 GB | **você controla** | **zero** |
| Manutenção | baixa | média | baixa |
| SQL/RLS/API | pronto | pronto | não |

| UI/stack | Prós | Contras |
|---|---|---|
| Streamlit | rápido de escrever | rerun, travamento, sem SEO |
| NiceGUI | reativo, Vue/Quasar | fork atual; sem backend compartilhado |
| **FastAPI + HTMX/Jinja** | SSR, SEO, simples | menos “widgets prontos” |
| Django | admin/baterias | mais pesado para começar |

| Arquitetura | Recomendação |
|---|---|
| Monólito modular + worker | **sim** |
| Microserviços | **não agora** (rever com escala/times) |

---

## 8. Roadmap do feriado (sugestão)

1. **Export do Supabase** atual → arquivo morto 2026 (antes de 22/12).
2. **Inventário técnico + matriz de decisão** (dominar o 2026).
3. **Fechar a arquitetura 2027**: local-first (self-host ou SQLite), UI (FastAPI+HTMX/Jinja
   ou Django), worker.
4. **Esqueleto 2027**: `services` reutilizados, **uma fonte de verdade**, contrato de plugin,
   worker de notificações.
5. **`reset_ano.py` + bootstrap 2027** (conteúdo preservado) + smoke tests.
6. Streamlit segue de pé como **fallback** até a paridade, migrando **tela a tela**.

---

## 9. Checklist antes de deletar o Supabase (22/12)

- [x] **Export completo (JSONL/CSV) de todas as tabelas** — feito em 11/12:
  `data/backups/supabase_2026/` (32 tabelas, 44.885 linhas, 28,1 MB) + `.zip` (5,1 MB).
- [x] **Backup local de fechamento validado** — round-trip local (JSONL/CSV → SQLite
  temporário) em `data/backups/supabase_2026/validacao.{json,txt}`: 32/32 tabelas OK,
  0 órfãos.
- [ ] Guardar URLs/credenciais antigas em local seguro (fora do repo).
- [ ] Definir o destino 2027: Cloud só conteúdo público / self-hosted / SQLite.
- [ ] **Registrar no iSeduc todas as aulas de Manutenção de Sistemas** (pendência do ano).
- [ ] Confirmar o `reset_ano.py` (o que zera × o que preserva).
- [ ] Copiar o `.zip` do export para mídia externa (offsite) antes do dia 22.

---

## 10. Questões abertas (decidir no feriado)

1. “Gestão” 2027 será **self-hosted no PC01** ou **SQLite local** puro?
2. O **portal público** (SEO) será um projeto separado (SSR/estático) desde o início?
3. Stack da gestão: **FastAPI+HTMX/Jinja**, **Django** ou manter **Streamlit** no backoffice?
4. Quais **plugins são essenciais** em 2027: Notas, Frequência, Atividades, Avaliações,
   Gerador, Monitor, Agenda…?
5. Comunicação: **mural + e-mail + Telegram** já no 2027? WhatsApp fica como copiar/colar?
6. Quem mais acessa o sistema (professores, coordenação)? Isso muda auth e deploy.

---

> **Resumo em uma frase:** 2026 provou o valor (dados, automação, monitor, fichas); 2027
> deve ser **local-first para dados de alunos**, **portal público SSR para SEO**, **monólito
> modular + worker** (sem microsserviços) e **tudo documentado** — começando pelo export do
> Supabase e pelo mapa do que já foi feito.
