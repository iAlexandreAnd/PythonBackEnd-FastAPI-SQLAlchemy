create table appointments (
  id bigserial primary key,
  -- UNIQUE: one availability can be booked at most once.
  -- This is the database-level guarantee against double booking.
  doctor_availability_id bigint not null unique
    references doctor_availabilities(id) on delete restrict,
  created_at timestamp with time zone not null default now()
);
