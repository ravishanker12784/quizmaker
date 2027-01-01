grant usage on schema public to service_role;

grant select, insert, update, delete
on public.book_chunks to service_role;

grant execute
on function public.match_chunks to service_role;