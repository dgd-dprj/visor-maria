-- Criar novidade à mão (issue #123): a origem da novidade (IA ou manual), o evento criado_manualmente e a versão manual.
alter table visor.novidades add column origem text not null default 'ia' check (origem in ('ia', 'manual'));

alter table visor.novidade_eventos drop constraint novidade_eventos_evento_check;
alter table visor.novidade_eventos add constraint novidade_eventos_evento_check
    check (evento in ('gerado', 'editado', 'pedida_outra', 'rejeitado', 'revisado', 'publicado', 'reaberto', 'criado_manualmente'));

alter table visor.novidade_versoes drop constraint novidade_versoes_origem_check;
alter table visor.novidade_versoes add constraint novidade_versoes_origem_check check (origem in ('gerada', 'editada', 'regerada', 'manual'));
