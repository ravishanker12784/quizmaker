create extension if not exists vector with schema extensions;

create table book_chunks (
  id bigint generated always as identity primary key,
  book text not null,
  part int not null,
  content text not null,
  embedding extensions.vector(768) not null
);

alter table book_chunks enable row level security;

create function match_chunks(query_embedding extensions.vector(768), book_name text)
returns table (content text)
language sql stable
set search_path = public, extensions
as $$
  select content from book_chunks
  where book = book_name
  order by embedding <=> query_embedding
  limit 4;
$$;