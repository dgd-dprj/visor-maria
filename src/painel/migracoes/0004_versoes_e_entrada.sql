-- Editar o texto e "pedir outra" (issue #118): o que o modelo recebeu, para gerar de novo, e cada versão do texto.

alter table visor.novidades add column entrada jsonb;  -- título e descrição do PR, trecho do código e telas; os prints ficam em novidade_imagens

create table visor.novidade_versoes (
    id             uuid primary key default gen_random_uuid(),
    novidade_id    uuid not null references visor.novidades (id) on delete cascade,
    numero         integer not null,
    origem         text not null check (origem in ('gerada', 'editada', 'regerada')),
    conteudo       jsonb not null,           -- o texto inteiro da versão (o JSON do esquema)
    modelo         text,
    versao_prompt  text,
    tokens_entrada integer,
    tokens_saida   integer,
    por            text,                     -- resumo do email, ou "sistema"
    criado_em      timestamptz not null default now(),
    unique (novidade_id, numero)
);

create index novidade_versoes_da_novidade on visor.novidade_versoes (novidade_id, numero);
