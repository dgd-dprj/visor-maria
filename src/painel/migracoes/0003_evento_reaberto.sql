-- A fila "Novidades para revisar" (issue #118): uma rejeitada pode voltar a rascunho, e isso entra no histórico.
alter table visor.novidade_eventos drop constraint novidade_eventos_evento_check;
alter table visor.novidade_eventos add constraint novidade_eventos_evento_check
    check (evento in ('gerado', 'editado', 'pedida_outra', 'rejeitado', 'revisado', 'publicado', 'reaberto'));
