-- Banco do Visor (issue #118): as novidades, as imagens delas e o histórico da revisão.
-- Todos os ids são uuid. Nada aqui guarda dado pessoal: quem revisa fica como resumo (SHA-256) do email, ou "sistema".

create schema if not exists visor;

create table visor.novidades (
    id              uuid primary key default gen_random_uuid(),
    chave           text not null unique,  -- slug estável: vira /notificacoes/<chave> e a marca de lido
    tipo            text not null check (tipo in ('tela', 'botao', 'mudanca')),
    aplicacao       text not null,         -- Visor, Maria ou Todas as aplicações
    titulo          text not null,
    resumo          text not null,
    corpo           jsonb not null,        -- conteúdo estruturado (versao_esquema, onde_fica, passos, capa, antes_depois)
    status          text not null default 'rascunho' check (status in ('rascunho', 'revisado', 'publicado', 'rejeitado')),
    pr_numero       integer,
    pr_url          text,
    issue_numero    integer,
    commit_sha      text,
    modelo          text,                  -- modelo do Bedrock usado
    regiao          text,
    versao_prompt   text,
    tokens_entrada  integer,
    tokens_saida    integer,
    checagem        jsonb not null default '{}'::jsonb,
    revisado_por    text,
    criado_em       timestamptz not null default now(),
    atualizado_em   timestamptz not null default now(),
    revisado_em     timestamptz,
    publicado_em    timestamptz,           -- o dia em que a mudança entrou na produção (é a data que a lista mostra)
    constraint novidades_um_rascunho_por_pr unique (aplicacao, pr_numero),
    constraint novidades_publicada_tem_data check (status <> 'publicado' or publicado_em is not null)
);

create index novidades_publicadas on visor.novidades (publicado_em desc) where status = 'publicado';

create table visor.novidade_imagens (
    id          uuid primary key default gen_random_uuid(),
    novidade_id uuid not null references visor.novidades (id) on delete cascade,
    papel       text not null check (papel in ('capa', 'antes', 'depois', 'passo')),
    ordem       integer not null default 0,
    s3_chave    text,                      -- a imagem no S3 (bucket privado, chave com uuid)
    arquivo     text,                      -- as antigas, em assets/novidades/, até irem para o S3
    alt         text not null,
    legenda     text,
    largura     integer,
    altura      integer,
    criado_em   timestamptz not null default now(),
    constraint novidade_imagens_tem_origem check (s3_chave is not null or arquivo is not null)
);

create index novidade_imagens_da_novidade on visor.novidade_imagens (novidade_id, papel, ordem);

create table visor.novidade_eventos (
    id          uuid primary key default gen_random_uuid(),
    novidade_id uuid not null references visor.novidades (id) on delete cascade,
    evento      text not null check (evento in ('gerado', 'editado', 'pedida_outra', 'rejeitado', 'revisado', 'publicado')),
    por         text,                      -- resumo do email, ou "sistema"
    detalhe     jsonb not null default '{}'::jsonb,
    em          timestamptz not null default now()
);

create index novidade_eventos_da_novidade on visor.novidade_eventos (novidade_id, em);
