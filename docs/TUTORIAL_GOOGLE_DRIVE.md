# Tutorial: Acesso ao Google Drive no SysAva

Guia passo a passo para configurar uma **service account** (conta bot) do Google
Cloud para que o SysAva baixe e envie arquivos de uma pasta do Google Drive.

> A configuração é feita pela própria interface: **Extensões e Plugins → ☁️ Drive**.
> Não é necessário editar arquivos manualmente.

---

## 1. Criar o projeto no Google Cloud

1. Acesse <https://console.cloud.google.com> e faça login com uma conta Google.
2. No topo, clique em **Selecionar projeto → Novo projeto**.
3. Dê um nome (ex.: `sysava-drive`) e clique em **Criar**.
4. Com o projeto selecionado, abra **APIs e serviços → Biblioteca**.
5. Procure por **Google Drive API**, selecione e clique em **Ativar**.

---

## 2. Criar a service account (conta bot)

1. No menu, abra **IAM e administrador → Contas de serviço**.
2. Clique em **Criar conta de serviço**.
3. Informe um nome (ex.: `sysava-bot`) e clique em **Criar e continuar**.
4. Não é necessário dar papéis no projeto; clique em **Continuar → Concluir**.
5. Na lista, copie o **e-mail** da conta criada — algo como
   `sysava-bot@sysava-drive.iam.gserviceaccount.com`.
   Esse é o "bot" que precisará ter acesso à pasta.

---

## 3. Gerar o arquivo JSON da chave

1. Clique na service account criada.
2. Abra a aba **Chaves → Adicionar chave → Criar nova chave**.
3. Escolha o tipo **JSON** e clique em **Criar**.
4. O arquivo `.json` será baixado automaticamente.
   Ele contém `client_email`, `private_key` etc.
   **Mantenha esse arquivo em segredo** — não compartilhe nem envie ao Git.

---

## 4. Compartilhar a pasta do Drive com o bot

1. No Google Drive, abra (ou crie) a pasta que o SysAva vai usar
   (ex.: a pasta `repo` com plugins, ou a pasta raiz do projeto).
2. Clique em **Compartilhar**.
3. Adicione o **e-mail da service account** (o mesmo do passo 2).
4. Dê permissão de **Editor** e confirme.
5. Copie o **ID da pasta** a partir do link aberto no navegador:

   ```
   https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQrStUvWxYz
                                       └──────────── este é o ID ────────────┘
   ```

---

## 5. Configurar no SysAva

1. No SysAva, abra **Extensões e Plugins → ☁️ Drive**.
2. Se ainda não houver credenciais, o painel **⚙️ Configurar credenciais e pasta do Drive** já aparece aberto.
3. Abra o arquivo `.json` baixado em um editor de texto, copie **todo o conteúdo**
   (do `{` até o `}`) e cole no campo **JSON da service account**.
4. No campo **ID da pasta do Drive**, cole o ID copiado no passo 4.
   (Se deixar o valor padrão, será usada a pasta configurada anteriormente ou a padrão do app.)
5. Clique em **💾 Salvar configuração**.

Os dados ficam gravados localmente na pasta de dados do SysAva:

- `data/drive_credentials.json` — JSON da service account
- `data/drive_config.json` — ID da pasta

> Em instalação local pelo código, `data/` fica na raiz do projeto.
> No app empacotado, fica na pasta de documentos `SysAva/data/`.

---

## 6. Testar a conexão

Na aba **Drive**, com as credenciais configuradas:

1. Clique em **🔄 Testar conexão**.
   Deve aparecer a quantidade de itens na raiz do Drive e a listagem (nome, tipo, modificação).
2. Use os botões disponíveis conforme a necessidade:
   - **⬇️ Baixar repo/plugins** — baixa a pasta `repo` do Drive para `data/repo`.
   - **⬆️ Enviar banco local** — envia o `escola_ativa.db` local para a pasta do Drive.
   - **⬇️ Baixar banco do Drive** — substitui o banco local pelo do Drive
     (marque a confirmação antes).

---

## Observações importantes

- **Cota da service account:** ela consegue **baixar** e **atualizar** arquivos
  existentes, mas o Meu Drive de uma service account não tem cota para **criar**
  arquivos novos. Se precisar enviar um arquivo novo (ex.: `escola_ativa.db`),
  envie-o uma vez pelo Drive web ou use um **Shared Drive** (Drives
  compartilhados) com a service account como membro.
- **Segurança:** os arquivos de credencial contêm uma chave privada. Não os
  commite, não os compartilhe e, se vazar, revogue a chave no Google Cloud e
  gere outra.
- **Trocar a pasta depois:** basta abrir novamente o painel **⚙️ Configurar
  credenciais e pasta do Drive**, alterar o ID e salvar (o JSON pode ficar em branco
  para manter o atual).

---

## Problemas comuns

| Sintoma | Causa provável | Solução |
|---|---|---|
| "Credenciais não encontradas" | JSON não salvo | Cole o JSON no painel e salve |
| "JSON inválido" ou campo obrigatório ausente | Conteúdo copiado incompleto | Copie o JSON inteiro do `{` ao `}` |
| "File not found" (404) / permissão negada | Pasta não compartilhada com o bot ou ID errado | Compartilhe a pasta com o e-mail da service account como **Editor** e confira o ID |
| "Google Drive API has not been used" | API não ativada | Ative a **Google Drive API** no projeto (passo 1) |
| "storageQuotaExceeded" ao enviar | Service account sem cota para criar arquivo | Envie o arquivo uma vez pelo Drive web ou use um Shared Drive |
