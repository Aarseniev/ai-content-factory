-- The content plan. n8n calls the functions here, so a video is never made or posted twice, also not after a crash.
-- Safe to run again after every update.
create schema if not exists content;
set search_path = content;

create table if not exists videos (
  id          bigint generated always as identity primary key,
  source_key  text not null unique,              -- the same article, message or sheet row is taken only once
  origin      text not null,                     -- blog, telegram or sheet
  topic       text not null default '',
  links       text[] not null default '{}',
  -- idea: waits for "Make it"   waiting: will be made   review: waits for the owner   approved: has a time
  -- published   rejected   problem: a person has to look
  status      text not null default 'waiting' check (status in ('idea', 'waiting', 'making', 'review', 'approved', 'published', 'rejected', 'problem')),
  version     int not null default 1,
  wish        text not null default '',
  before      jsonb,                             -- the sentences of the last version, so the next one is different
  script      jsonb,
  video       jsonb,
  tries       int not null default 0,
  next_at     timestamptz not null default now(),
  publish_at  timestamptz,
  message_id  bigint,                            -- the message with the video in Telegram
  note        text not null default '',
  created_at  timestamptz not null default now(),
  changed_at  timestamptz not null default clock_timestamp(),
  synced_at   timestamptz,                       -- what the Google Sheet knows
  in_sheet    boolean not null default true      -- false: the row in the sheet does not have its number yet
);
create unique index if not exists one_per_slot on videos (publish_at) where status in ('approved', 'published');

create table if not exists posts (
  video_id  bigint not null references videos on delete cascade,
  channel   text not null check (channel in ('youtube', 'instagram', 'tiktok')),
  -- sending: n8n is at it   unsure: nobody knows if it went out, so it is never sent again by itself
  state     text not null default 'planned' check (state in ('planned', 'sending', 'posted', 'failed', 'unsure')),
  url       text not null default '',
  error     text not null default '',
  tries     int not null default 0,
  next_at   timestamptz not null,
  since     timestamptz,
  primary key (video_id, channel)
);

create or replace function touch() returns trigger language plpgsql as $$
begin
  if to_jsonb(new) - 'synced_at' - 'changed_at' - 'in_sheet' is distinct from to_jsonb(old) - 'synced_at' - 'changed_at' - 'in_sheet' then
    new.changed_at := clock_timestamp();
  end if;
  return new;
end $$;
create or replace trigger touch before update on videos for each row execute function content.touch();

-- A new topic. Returns the number and whether it is new.
create or replace function add_idea(p jsonb) returns table (id bigint, is_new boolean, topic text, link text) language plpgsql as $$
#variable_conflict use_column
declare
  v videos;
  l text[] := coalesce((select array_agg(distinct x) from jsonb_array_elements_text(coalesce(p->'links', '[]')) x where x ~* '^https?://'), '{}');
begin
  insert into videos (source_key, origin, topic, links, status, note, in_sheet)
  values (p->>'key', p->>'origin', left(coalesce(p->>'topic', ''), 300), l[1:5],
          case when l = '{}' then 'problem' when p->>'ask' = 'true' then 'idea' else 'waiting' end,
          case when l = '{}' then 'Please add a link to a page with the facts.' else '' end, p->>'origin' <> 'sheet')
  on conflict (source_key) do nothing returning * into v;
  if found then
    return query select v.id, true, v.topic, v.links[1];
  else
    return query select x.id, false, x.topic, x.links[1] from videos x where x.source_key = p->>'key';
  end if;
end $$;

-- One video to work on. A job that was lost, for example because the server restarted, comes back after 30 minutes.
create or replace function next_job() returns setof videos language sql as $$
  update content.videos set status = 'making', tries = tries + 1, next_at = now() + interval '30 minutes'
  where id = (select id from content.videos where status in ('waiting', 'making') and next_at <= now() order by next_at, id for update skip locked limit 1)
  returning *;
$$;

-- A result counts only if the owner has not asked for another version or stopped the video in the meantime.
create or replace function save_script(p_id bigint, p_version int, p jsonb) returns setof videos language sql as $$
  update content.videos set script = p, topic = case when topic = '' then p->>'title' else topic end
  where id = p_id and version = p_version and status = 'making' returning *;
$$;

create or replace function save_video(p_id bigint, p_version int, p jsonb) returns setof videos language sql as $$
  update content.videos set video = p where id = p_id and version = p_version and status = 'making' returning *;
$$;

create or replace function shown(p_id bigint, p_version int, p_message bigint) returns setof videos language sql as $$
  update content.videos set status = 'review', message_id = p_message, tries = 0, note = ''
  where id = p_id and version = p_version and status = 'making' returning *;
$$;

-- Something did not work. final: trying again will not help. Returns a row only if a person has to know.
create or replace function making_failed(p_id bigint, p_version int, p_why text, p_final boolean) returns setof videos language plpgsql as $$
begin
  -- n8n passes the answer of the studio on as: 422 - "{\"error\":\"The reason.\"}". A person gets only the reason.
  p_why := left(coalesce(rtrim(substring(p_why from 'error\\*":\s*\\*"(.*)\\*"\s*}'), '\'), p_why), 500);
  return query update content.videos v set
    status = case when p_final or v.tries >= 4 then 'problem' else 'waiting' end,
    next_at = now() + make_interval(mins => v.tries * v.tries * 5),
    note = p_why
  where v.id = p_id and v.version = p_version and v.status = 'making' and (p_final or v.tries >= 4) returning *;
  if not found then
    update content.videos v set status = 'waiting', next_at = now() + make_interval(mins => v.tries * v.tries * 5), note = p_why
    where v.id = p_id and v.version = p_version and v.status = 'making';
  end if;
end $$;

-- The next free time: p_days are ISO weekdays (1 is Monday), p_times like {09:00,17:30}.
create or replace function next_slot(p_days int[], p_times text[], p_zone text) returns timestamptz language sql stable as $$
  select s from (
    select ((d::date + t::time) at time zone p_zone) as s
    from generate_series((now() at time zone p_zone)::date, (now() at time zone p_zone)::date + 400, interval '1 day') d, unnest(p_times) t
    where extract(isodow from d)::int = any (p_days)
  ) x
  where s > now() + interval '5 minutes' and not exists (select from content.videos v where v.publish_at = s and v.status in ('approved', 'published'))
  order by s limit 1;
$$;

-- Everything the owner does in Telegram: a button, an answer to a video, or a new topic. Returns the text to send back.
create or replace function incoming(p jsonb) returns table (answer text) language plpgsql as $$
declare
  v content.videos;
  what text := split_part(coalesce(p->>'button', ''), ':', 1);
  said text := btrim(coalesce(p->>'text', ''));
  l jsonb;
  slot timestamptz;
  zone text := p->>'zone';
begin
  if what <> '' then
    select * into v from content.videos where id = split_part(p->>'button', ':', 2)::bigint for update;
    if not found then return query select 'This video is not in the plan any more.'; return; end if;
    if v.version <> split_part(p->>'button', ':', 3)::int then return query select 'This is an old version. Please use the newest message.'; return; end if;
  elsif p->>'reply_to' is not null then
    select * into v from content.videos where message_id = (p->>'reply_to')::bigint for update;
    if not found then return query select 'Please answer to the newest video.'; return; end if;
    if said = '' then return query select 'Please write what should be different.'; return; end if;
    what := 'again';
  else
    select coalesce(jsonb_agg(m[1]), '[]') into l from regexp_matches(said, 'https?://[^\s<>"]+', 'gi') m;
    if l = '[]' then
      return query select 'Send me a topic with a link to a page that has the facts. For example: How to water tomatoes https://example.com/tomatoes'; return;
    end if;
    select x.id into v.id from content.add_idea(jsonb_build_object('key', 'telegram:' || (p->>'update_id'), 'origin', 'telegram', 'links', l,
      'topic', btrim(regexp_replace(regexp_replace(said, 'https?://[^\s<>"]+', '', 'gi'), '\s+', ' ', 'g')))) x;
    return query select 'Video ' || v.id || ' is on the list. You get it here in a few minutes.'; return;
  end if;

  if what = 'make' then
    if v.status <> 'idea' then return query select 'This one is already on the list.'; return; end if;
    update content.videos set status = 'waiting', next_at = now() where id = v.id;
    return query select 'Video ' || v.id || ' is on the list. You get it here in a few minutes.';
  elsif what = 'skip' then
    if v.status <> 'idea' then return query select 'This one is already on the list.'; return; end if;
    update content.videos set status = 'rejected' where id = v.id;
    return query select 'Skipped.';
  elsif what = 'approve' then
    if v.status in ('approved', 'published') then
      return query select 'Already approved for ' || to_char(v.publish_at at time zone zone, 'FMDay, FMDD FMMonth, HH24:MI') || '.'; return;
    elsif v.status <> 'review' then return query select 'This video can not be approved now.'; return; end if;
    perform pg_advisory_xact_lock(hashtext('content.slot'));          -- two taps at the same moment never get the same time
    slot := content.next_slot((select array_agg(x::int) from jsonb_array_elements_text(p->'days') x), (select array_agg(x) from jsonb_array_elements_text(p->'times') x), zone);
    if slot is null then return query select 'There is no free time in the plan. Please check publish_days and publish_times in the settings.'; return; end if;
    update content.videos set status = 'approved', publish_at = slot where id = v.id;
    insert into content.posts (video_id, channel, next_at) select v.id, x, slot from jsonb_array_elements_text(p->'channels') x on conflict do nothing;
    return query select 'Approved. Video ' || v.id || ' goes out on ' || to_char(slot at time zone zone, 'FMDay, FMDD FMMonth, HH24:MI') || '.';
  elsif what = 'stop' or what = 'reject' then
    if v.status not in ('review', 'approved', 'problem') or exists (select from content.posts where video_id = v.id and state not in ('planned', 'failed')) then
      return query select 'Too late, this video is not waiting any more.'; return;
    end if;
    update content.videos set status = 'rejected', publish_at = null where id = v.id;
    delete from content.posts where video_id = v.id;
    return query select 'Video ' || v.id || ' is stopped. Nothing will be posted.';
  elsif what = 'again' then
    if v.status not in ('review', 'problem') then return query select 'This video can not be changed now.'; return; end if;
    update content.videos set status = 'waiting', version = version + 1, wish = left(said, 500), tries = 0, next_at = now(), note = '',
      before = case when script is null then before else (select jsonb_agg(s->'say') from jsonb_array_elements(script->'scenes') s) end, script = null, video = null
    where id = v.id;
    return query select 'OK, I make another version of video ' || v.id || '.';
  else
    return query select 'I do not know this button.';
  end if;
end $$;

-- One post that is due.
create or replace function next_post() returns table (id bigint, channel text, title text, description text, hashtags jsonb, file text, tries int) language plpgsql as $$
#variable_conflict use_column
begin
  return query
  with c as (
    update content.posts p set state = 'sending', tries = p.tries + 1, since = now()
    where (p.video_id, p.channel) = (
      select q.video_id, q.channel from content.posts q join content.videos v on v.id = q.video_id
      where q.state = 'planned' and q.next_at <= now() and v.status = 'approved' order by q.next_at, q.video_id, q.channel for update of q skip locked limit 1)
    returning p.*)
  select v.id, c.channel, v.script->>'title', v.script->>'description', v.script->'hashtags', v.video->>'video', c.tries
  from c join content.videos v on v.id = c.video_id;
end $$;

-- p_sure: false if the network broke in the middle, so nobody knows if the post went out.
-- Returns a text if a person should know: all done, a post failed for good, or a post is unsure.
create or replace function post_result(p_id bigint, p_channel text, p_url text, p_error text, p_sure boolean) returns table (news text) language plpgsql as $$
declare
  p content.posts;
  links text;
  bad text;
begin
  update content.posts set
    state = case when p_error = '' then 'posted' when not p_sure then 'unsure' when tries >= 3 then 'failed' else 'planned' end,
    url = coalesce(p_url, ''), error = left(p_error, 500), next_at = now() + interval '15 minutes'
  where video_id = p_id and channel = p_channel and state = 'sending' returning * into p;
  if not found then return; end if;
  if p.state = 'unsure' then
    return query select initcap(p_channel) || ' broke off while video ' || p_id || ' was sent. Please look at the channel: if it is not there, post it by hand. I do not send it again, so it never appears twice. (' || p.error || ')';
  elsif p.state = 'failed' then
    return query select initcap(p_channel) || ' refused video ' || p_id || ' three times: ' || p.error;
  end if;
  if not exists (select from content.posts where video_id = p_id and state in ('planned', 'sending')) then
    select string_agg(initcap(channel) || ': ' || coalesce(nullif(url, ''), 'posted'), e'\n' order by channel) filter (where state = 'posted'),
           string_agg(initcap(channel), ', ' order by channel) filter (where state <> 'posted') into links, bad from content.posts where video_id = p_id;
    update content.videos set status = case when bad is null then 'published' else 'problem' end, note = coalesce('Not posted or not sure: ' || bad, '') where id = p_id;
    if links is not null then return query select 'Video ' || p_id || ' is out.' || e'\n' || links; end if;
  else
    update content.videos set changed_at = now() where id = p_id;
  end if;
end $$;

-- Posts that were on the way when the server stopped. Nobody knows if they went out.
create or replace function lost_posts() returns table (news text) language sql as $$
  select r.news from content.posts p, content.post_result(p.video_id, p.channel, '', 'The server stopped in the middle.', false) r
  where p.state = 'sending' and p.since < now() - interval '40 minutes';
$$;

-- Rows for the Google Sheet
create or replace function for_sheet(p_zone text) returns table (id bigint, changed text, topic text, link text, status text, title text, script text, publish_at text, posts text, note text) language sql stable as $$
  select v.id, v.changed_at::text, v.topic, coalesce(array_to_string(v.links, ' '), ''),
    case v.status when 'idea' then 'Idea' when 'waiting' then 'Waiting' when 'making' then 'In work' when 'review' then 'Please check' when 'approved' then 'Scheduled'
      when 'published' then 'Published' when 'rejected' then 'Rejected' else 'Problem' end,
    coalesce(v.script->>'title', ''),
    coalesce((select string_agg(s->>'say', ' ') from jsonb_array_elements(v.script->'scenes') s), ''),
    coalesce(to_char(v.publish_at at time zone p_zone, 'YYYY-MM-DD HH24:MI'), ''),
    coalesce((select string_agg(initcap(p.channel) || ' ' || coalesce(nullif(p.url, ''), p.state), e'\n' order by p.channel) from content.posts p where p.video_id = v.id), ''),
    v.note
  from content.videos v where v.in_sheet and v.changed_at is distinct from v.synced_at order by v.changed_at limit 50;
$$;
