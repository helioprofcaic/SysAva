# Tutorial: Configuração do Supabase no SysAva

Guia passo a passo para conectar o SysAva a um projeto Supabase (PostgreSQL na nuvem) e preparar o banco.

> O SysAva também funciona **offline** com SQLite local. O Supabase é usado para sincronizar/centralizar os dados entre computadores e com o portal na nuvem.

---

## 1. Criar o projeto no Supabase

1. Acesse <https://supabase.com> e crie uma conta (ou faça login).
2. Clique em **New project**.
3. Preencha:
   - **Name:** ex.: `sysava-escola`
   - **Database Password:** guarde essa senha em local seguro.
   - **Region:** a mais próxima (ex.: South America / São Paulo).
4. Aguarde alguns minutos até o projeto ficar pronto.

---

## 2. Copiar URL e chave do projeto

1. No painel do projeto, copie a **Project URL** em **Project Settings → Data API**
   (algo como `https://abcdefgh.supabase.co`).
2. Em **Project Settings → API Keys**, copie a **Publishable key** (em projetos
   criados antes da mudança do painel, procure o **anon public key** em
   **Project Settings → API**).
3. **Nunca** use aqui a **Secret key** (equivale à antiga `service_role`) nem
   exponha a chave em prints/arquivos versionados. A publishable/anon key é a
   destinada ao cliente e é a única que o SysAva aceita.

---

## 3. Informar as credenciais no SysAva

Escolha **uma** das formas:

### Opção A — Pela interface (mais simples)

1. No SysAva, abra **Admin → ⚙️ Setup**.
2. No bloco **1 Conexao com Banco de Dados (Supabase)**, cole a **Project URL** e a **Anon Public Key**.
3. Clique em **Salvar Credenciais (Sessao Atual)**.
4. Deve aparecer **"Conectado ao Supabase com sucesso!"**.

> Nesse modo a credencial vale para a sessão atual. Para persistir entre reinícios, use as opções B ou C.

### Opção B — Arquivo `.env` (app local/desktop)

Crie o arquivo `.env` na pasta de dados do SysAva (na raiz do projeto em execução pelo código; em instalação empacotada, na pasta de documentos `SysAva`, onde ficam `data/` e `plugins/`):

```env
SUPABASE_URL=https://SEU_PROJETO.supabase.co
SUPABASE_KEY=sb_publishable_xxxxxxxx
```

O valor é o mesmo da **Publishable key** da tela *Connect* do Supabase
(que também aparece como `SUPABASE_PUBLISHABLE_KEY=` — o SysAva aceita os dois
nomes). **Não** copie `SUPABASE_SECRET_KEY` nem `SUPABASE_JWKS_URL`.

O SysAva carrega `.env` automaticamente ao iniciar (raiz, `data/.env` ou pasta de execução). Reinicie o app depois de criar/editar.

### Opção C — Secrets (Streamlit Cloud)

Em `.streamlit/secrets.toml` (local) ou nos **Secrets** do Streamlit Cloud:

```toml
SUPABASE_URL = "https://SEU_PROJETO.supabase.co"
SUPABASE_KEY = "sb_publishable_xxxxxxxx"
```

---

## 4. Criar as tabelas do banco (primeira vez)

1. Ainda em **Admin → ⚙️ Setup**, abra **2️⃣ Criar Estrutura do Banco (Primeira Vez)**.
2. Copie o código SQL exibido no campo (vem de `docs/DATABASE_MODEL.md`).
3. No Supabase, abra **SQL Editor → New query**, cole o SQL e clique em **Run**.
4. Volte ao SysAva e clique em **Já executei o SQL, verificar novamente**.

Se aparecer algum erro de estrutura desatualizada (ex.: coluna `status`/`is_portal` em `app_users`), execute novamente o SQL atualizado do `DATABASE_MODEL.md`.

---

## 5. Dados básicos e cadastros

No **Admin → ⚙️ Setup**:

1. **3️⃣ Dados da Escola:** informe nome da escola e GRE e clique em **Salvar Dados da Escola**.
2. **4️⃣ Importar Estrutura:** cole o conteúdo do `Escola.txt` (turmas e disciplinas) e clique em **Processar Importação**.
3. **5️⃣ Importar / Exportar Cadastros (prof_iseduc):** envie o pacote `.zip`/`.json` gerado pelo prof_iseduc (escola, turmas, disciplinas e alunos) e clique em **Aplicar importação de cadastros**.

Alternativa: use **Portal → 🧙 Wizard**, faça login no iSeduc com o botão **Abrir portal iSeduc e extrair meus dados** e depois **Importar dados extraídos para o banco agora** (requer o banco já conectado e com a estrutura criada).

---

## 6. Conferir se funcionou

- Em **Home / Aulas / Admin**, os dados (escola, turmas, disciplinas, alunos) devem aparecer normalmente.
- Em **Admin → Setup**, o status deve mostrar **Conectado ao Supabase com sucesso!**.

---

## Problemas comuns

| Sintoma | Causa provável | Solução |
|---|---|---|
| "Desconectado" mesmo com secrets | Cliente antigo em cache | Clique em **Salvar Credenciais** ou reinicie o app |
| "Estrutura do banco não existe" | SQL não executado | Rode o SQL da seção 4 no SQL Editor |
| Coluna `status`/`is_portal` ausente | Schema antigo | Execute novamente o SQL atualizado do `DATABASE_MODEL.md` |
| Dados não atualizam após salvar | Cache local | Aguarde o TTL ou limpe o cache/reinicie |
| Erro de rede/timeout | Internet ou URL/chave errada | Confira URL e `anon key` em Project Settings → API |

> **Cota do plano gratuito:** o Supabase gratuito tem limite de **5 GB de egress/mês**. Evite `select("*")` em listagens pesadas e mantenha o cache local ligado (já é o padrão).
