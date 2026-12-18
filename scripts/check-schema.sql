-- Fail if the full initialization did not run (the backend alone can create users).
SELECT 'public.users'::regclass, 'public.events'::regclass,
       'public.event_tags'::regclass, 'public.event_participants'::regclass,
       'public.event_comments'::regclass, 'public.event_ratings'::regclass,
       'public.user_favorite_events'::regclass, 'public.notifications'::regclass,
       'public.cleanup_old_notifications()'::regprocedure;
