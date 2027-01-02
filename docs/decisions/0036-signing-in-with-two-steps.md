# 36. A second step at sign-in, for whoever wants one

Date: 2027-01-02. Status: accepted.

## Context

There are no passwords. A link in an email signs you in, so whoever can read your email can read your letters too. A
lost laptop stays signed in until somebody signs it out, and until now nobody could do that from elsewhere.

The link had a second problem. On an iPhone it opens in Safari, and the app on the home screen stays signed out.

## Decision

- In Settings people can add a code from an app on their phone. Supabase keeps the key and checks the codes. Our API
  turns away every token that hasn't been through both steps, and so does the storage for files.
- You get a spare code with it, which we make ourselves because Supabase's recovery codes aren't open to projects yet.
  It works once, turns the second step off and signs out all other devices. We only keep a fingerprint of it.
- "Sign out everywhere else" works within a minute. A token is good for an hour, so the API also looks up whether the
  session behind it still exists, and remembers the answer for a minute.
- An email tells people when the second step goes on or off, and when their account is deleted. If it wasn't them, they
  know.
- The sign-in email has six digits beside the button. Typed into the page, they sign you in where you are.

## Options we turned down

- A second step for everybody. It would cost testers more than it gives them, and a lost phone would lock people out.
- Codes by text message. They cost money, and numbers can be stolen.
- Passkeys. They're still [in beta](https://supabase.com/changelog/46458-passkeys-for-supabase-auth-beta) at Supabase and worth another look
  later.

## What it means

- Who loses both the phone and the spare code has to write to the owner, who takes the phone off in Supabase.
- Each request costs a look at the sessions once a minute for each person.
- The demo has no account, so it shows nothing of this.
