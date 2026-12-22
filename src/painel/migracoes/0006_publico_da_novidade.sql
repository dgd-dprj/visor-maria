-- Quem lê a novidade (issue #138): todos, ou só a administração. As que já existem ficam para todos.
alter table visor.novidades add column publico text not null default 'todos' check (publico in ('todos', 'administracao'));
