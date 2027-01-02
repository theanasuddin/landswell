# 31. Jobs also come from sites where many employers advertise

Date: 2027-01-02. Status: accepted. It goes on from decision 2, which turned SmartRecruiters down.

## Context

Until now every job came from an employer's own board on one of five systems. That's a clean source, but it only
knows the employers on our list. People look for jobs on the big job sites too. Most of those don't allow it:

- LinkedIn and JobTeaser forbid programs that collect ads. So do Duunitori and Laura.fi, unless they've said yes in
  writing.
- Job Market Finland gives its data to companies and organisations with a Finnish business ID.
- Careerjet's terms leave out a service like this one, and Jobly's interface is only for posting jobs.

Some do want others to read what they have. That's what this decision is about.

## Decision

Three more systems for job boards: Workable, SmartRecruiters and Personio. All three publish their boards for anyone
to read.

- Workable shuts out a program that asks for boards that aren't there. When someone looks for an employer by its name,
  it's asked last, and for one name only.
- SmartRecruiters has very large employers, with a thousand jobs of which a handful are in software. Of those only
  the jobs in software, data and AI come in, going by their titles.

Two job sites, each with the ads of many employers:

- [Platsbanken](https://arbetsformedlingen.se/platsbanken) is the site of Sweden's public employment service. Its
  [JobStream](https://jobstream.api.jobtechdev.se) tells which ads are new, changed or gone, and the data is free to
  use. We take the field "Data/IT", and only ads in English. The free database has room for some 5,000 open jobs, and
  a job whose ad is in Swedish nearly always asks for Swedish.
- [Himalayas](https://himalayas.app/api) has remote jobs, and its search returns those that people in a certain
  country may apply to. We ask for Finland and thirteen usual titles. Its terms want every job to link to Himalayas
  as the source, the link for applying to stay as it is, and the ads to go to no other job board. They don't.

A job site is a row among the companies, like an employer's board. It's read by the same tasks at the same pace, and
closes its jobs the same way when it has been silent for two weeks. What differs is that it tells what has changed
and not all it has, so we keep how far we've read.

One opening can now stand in three places. It's still one job. The employer's own ad stays if there is one, and the
other places become links on it. Two ads are of the same opening when one links to the other, or when employer, title
and place are the same and the texts are at least 60 percent alike. Between two ads on one board that's 90 percent,
because there it's more likely that an employer has two openings with the same title. When the employer takes the job
down, it's over, even if a job site still shows it.

## Options we turned down

- Reading Platsbanken through its search. Its own guide says to use the stream for that.
- Taking the whole of Platsbanken in one file to begin with. It has 300 MB, and a function on Vercel has neither the
  time nor the room. The first readings go back 60 days instead, five days at a time.
- Ads in Swedish. Those who want them can add one from its link, or its employer's board.
- A table of its own for job sites. Everything that reads, closes, counts and reports a board would have needed a
  second version.
- Showing both ads of one opening, next to each other. People would save one and get a reminder about the other.

## What it means

- `jobs.company_name` says whose job it is. `jobs.company_id` says where we have it from, which can be a job site.
- A job on a site has the chip "On Platsbanken", and the button says "Apply on Himalayas" when that's where it leads.
- There's no structured data about jobs for search engines, and there can't be for those from Himalayas.
- Norway's public service has a feed as well. It needs a key that they send by email, so it waits.
