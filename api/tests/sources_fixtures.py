"""Trimmed copies of what each job board sends, for tests."""

from html import escape
from typing import Any


def greenhouse_job(job_id: int = 4518015009, **overrides: Any) -> dict[str, Any]:
    job = {
        "id": job_id,
        "title": "Senior Data Engineer",
        "absolute_url": f"https://job-boards.greenhouse.io/wolt/jobs/{job_id}",
        "location": {"name": "Helsinki, Finland"},
        "first_published": "2026-11-25T13:39:37-05:00",
        "updated_at": "2026-12-01T10:00:00-05:00",
        "language": "en",
        "company_name": "Wolt",
        "departments": [{"id": 1, "name": "Engineering"}],
        "offices": [{"id": 2, "name": "Helsinki", "location": "Helsinki, Finland"}],
        "metadata": [{"id": 3, "name": "Employment Length", "value": "Full-time"}],
        "content": "&lt;p&gt;Build data pipelines with Python &amp;amp; SQL.&lt;/p&gt;",
    }
    job.update(overrides)
    return job


def lever_posting(posting_id: str = "db1dae89-5298-47f4-9021-55af495ed747") -> dict[str, Any]:
    return {
        "id": posting_id,
        "text": "Machine Learning Engineer",
        "categories": {
            "commitment": "Full time",
            "location": "Stockholm",
            "team": "Data",
            "allLocations": ["Stockholm", "Helsinki"],
        },
        "createdAt": 1764000000000,
        "country": "SE",
        "workplaceType": "hybrid",
        "description": "<div>Join us.</div>",
        "descriptionPlain": "Join us.",
        "lists": [{"text": "What you will do", "content": "<li>Train models</li>"}],
        "additional": "<div>Apply by Friday.</div>",
        "hostedUrl": f"https://jobs.lever.co/netlight/{posting_id}",
        "applyUrl": f"https://jobs.lever.co/netlight/{posting_id}/apply",
    }


def ashby_job(job_id: str = "84a27985-38f0-43aa-a0f3-9bbc93b3b512", **overrides: Any) -> dict:
    job = {
        "id": job_id,
        "title": "Backend Engineer",
        "department": "Engineering",
        "team": "Platform",
        "employmentType": "FullTime",
        "location": "Helsinki",
        "secondaryLocations": [
            {
                "location": "Remote - Europe",
                "address": {"postalAddress": {"addressCountry": "Portugal"}},
            }
        ],
        "publishedAt": "2026-09-29T14:25:17.233+00:00",
        "isListed": True,
        "isRemote": True,
        "workplaceType": "Hybrid",
        "address": {"postalAddress": {"addressLocality": "Helsinki", "addressCountry": "Finland"}},
        "jobUrl": f"https://jobs.ashbyhq.com/supercell/{job_id}",
        "applyUrl": f"https://jobs.ashbyhq.com/supercell/{job_id}/application",
        "descriptionHtml": "<p>Games backend in Go.</p>",
        "descriptionPlain": "Games backend in Go.",
        "compensation": {"compensationTierSummary": None},
    }
    job.update(overrides)
    return job


def recruitee_offer(offer_id: int = 1966837) -> dict[str, Any]:
    return {
        "id": offer_id,
        "slug": "data-analyst",
        "title": "Data Analyst",
        "description": "<p>Analyse product data.</p>",
        "requirements": "<ul><li>SQL</li></ul>",
        "location": "Helsinki, Uusimaa, Finland",
        "country_code": "FI",
        "locations": [
            {"city": "Helsinki", "state": "Uusimaa", "country": "Finland", "country_code": "FI"}
        ],
        "remote": False,
        "hybrid": True,
        "on_site": False,
        "employment_type_code": "fulltime_fixed_term",
        "published_at": "2026-05-29 12:07:10 UTC",
        "careers_url": "https://happeo.recruitee.com/o/data-analyst",
        "careers_apply_url": "https://happeo.recruitee.com/o/data-analyst/c/new",
        "department": "Product",
        "status": "published",
        "company_name": "Happeo",
        "translations": {"en": {"title": "Data Analyst"}},
    }


TEAMTAILOR_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:tt="https://teamtailor.com/locations">
  <channel>
    <title>Siili Solutions</title>
    <link>https://siili.teamtailor.com/jobs</link>
    <item>
      <title>Lead Data Architect</title>
      <description>&lt;p&gt;We make AI real.&lt;/p&gt;</description>
      <pubDate>Mon, 07 Dec 2026 16:41:23 +0200</pubDate>
      <link>https://siili.teamtailor.com/jobs/8850757-lead-data-architect</link>
      <remoteStatus>hybrid</remoteStatus>
      <guid>1d39100d-b6c4-4204-a801-bf23da635df4</guid>
      <tt:locations>
        <tt:location>
          <tt:name>Helsinki</tt:name>
          <tt:city>Helsinki</tt:city>
          <tt:country>Finland</tt:country>
        </tt:location>
        <tt:location>
          <tt:name>Tampere</tt:name>
          <tt:city>Tampere</tt:city>
          <tt:country>Finland</tt:country>
        </tt:location>
      </tt:locations>
      <tt:department>Data</tt:department>
    </item>
    <item>
      <title>Thesis worker, data platforms</title>
      <description>&lt;p&gt;Write your thesis with us.&lt;/p&gt;</description>
      <pubDate>Tue, 08 Dec 2026 09:00:00 +0200</pubDate>
      <link>https://siili.teamtailor.com/jobs/8850800-thesis-worker</link>
      <remoteStatus>none</remoteStatus>
      <guid>2e39100d-b6c4-4204-a801-bf23da635df4</guid>
    </item>
  </channel>
</rss>"""


def workable_job(code: str = "A1B2C3D4E5", **overrides: Any) -> dict[str, Any]:
    return {
        "title": "Data Engineer",
        "shortcode": code,
        "code": "",
        "employment_type": "Full-time",
        "telecommuting": False,
        "department": "Engineering",
        "url": f"https://apply.workable.com/j/{code}",
        "shortlink": f"https://apply.workable.com/j/{code}",
        "application_url": f"https://apply.workable.com/j/{code}/apply",
        "published_on": "2026-12-15",
        "created_at": "2026-12-14",
        "country": "Finland",
        "city": "Tampere",
        "state": "Pirkanmaa",
        "locations": [
            {
                "country": "Finland",
                "countryCode": "FI",
                "city": "Tampere",
                "region": "Pirkanmaa",
                "hidden": False,
            },
            {"country": "Germany", "countryCode": "DE", "city": "Ulm", "hidden": True},
        ],
        "description": "<p>Build pipelines in Python.</p>",
        **overrides,
    }


def smart_posting(number: int = 744000169000001, **overrides: Any) -> dict[str, Any]:
    """One in the list, which comes without the ad."""
    return {
        "id": str(number),
        "name": "Data Engineer",
        "uuid": "e944baa0-b130-40c9-acc6-000000000001",
        "refNumber": "60067",
        "company": {"identifier": "ExampleCranes", "name": "Example Cranes"},
        "releasedDate": "2026-12-31T07:18:15.151Z",
        "location": {
            "city": "Hyvinkää",
            "country": "fi",
            "remote": False,
            "hybrid": True,
            "fullLocation": "Hyvinkää, , Finland",
        },
        "department": {},
        "function": {"id": "engineering", "label": "Engineering"},
        "typeOfEmployment": {"id": "permanent", "label": "Full-time"},
        "customField": [{"fieldId": "1", "fieldLabel": "Region", "valueLabel": "North"}],
        "ref": f"https://api.smartrecruiters.com/v1/companies/ExampleCranes/postings/{number}",
        "creator": {"name": "Somebody Recruiting"},
        "language": {"code": "en-GB", "label": "English (UK)"},
        **overrides,
    }


def smart_ad(number: int = 744000169000001, **overrides: Any) -> dict[str, Any]:
    """The same with its ad."""
    page = f"https://jobs.smartrecruiters.com/ExampleCranes/{number}-data-engineer"
    return {
        **smart_posting(number),
        "postingUrl": page,
        "applyUrl": f"{page}?oga=true",
        "jobAd": {
            "sections": {
                "companyDescription": {"title": "Company Description", "text": "<p>We lift.</p>"},
                "jobDescription": {"title": "Job Description", "text": "<p>Move data.</p>"},
                "qualifications": {"title": "Qualifications", "text": "<ul><li>SQL</li></ul>"},
                "additionalInformation": {"title": "Additional Information", "text": ""},
                "videos": {"urls": []},
            }
        },
        "active": True,
        **overrides,
    }


def personio_position(number: int = 2919702, ad: str = "<p>Train models.</p>", **more: str) -> str:
    fields = {
        "office": "Munich",
        "department": "Engineering",
        "name": "Working Student Machine Learning (d/f/m)",
        "employmentType": "working_student",
        "schedule": "part-time",
        "createdAt": "2026-12-03T10:48:46+00:00",
        "applyUrl": f"https://example.jobs.personio.de/job/{number}",
        **more,
    }
    about = (
        "<jobDescription><name>Your tasks &amp; more</name>"
        f"<value><![CDATA[{ad}]]></value></jobDescription>"
        if ad
        else ""
    )
    rest = "".join(f"<{tag}>{text}</{tag}>" for tag, text in fields.items())
    return (
        f"<position><id>{number}</id>{rest}<jobDescriptions>{about}</jobDescriptions>"
        "<additionalOffices><office>Berlin</office></additionalOffices></position>"
    )


def personio_feed(*positions: str) -> str:
    listed = "".join(positions)
    return f'<?xml version="1.0" encoding="UTF-8"?><workzag-jobs>{listed}</workzag-jobs>'


def platsbanken_ad(number: int = 30000001, **overrides: Any) -> dict[str, Any]:
    """One in the stream, in the shape of JobTech's own model."""
    return {
        "id": str(number),
        "external_id": f"0000-{number}",
        "webpage_url": f"https://arbetsformedlingen.se/platsbanken/annonser/{number}",
        "headline": "Data Engineer",
        "application_deadline": "2027-01-31T23:59:59",
        "last_publication_date": "2027-01-31T23:59:59",
        "publication_date": "2026-12-30T08:15:00",
        "number_of_vacancies": 1,
        "description": {
            "text": "You build pipelines.",
            "text_formatted": (
                "<p>We run the ticket machines of the archipelago, and you build the pipelines "
                "that tell us how they are doing.</p><h2>What we ask of you</h2>"
                "<ul><li>You know Python and SQL.</li><li>You speak English.</li></ul>"
            ),
        },
        "employment_type": {"concept_id": "kpPX_CNN_gDU", "label": "Tillsvidareanställning"},
        "working_hours_type": {"concept_id": "6YE1_gAC_R2G", "label": "Heltid"},
        "duration": {"concept_id": "a7uU_j21_mkL", "label": "Tills vidare"},
        "employer": {
            "name": "Skärgårdens Automater AB",
            "workplace": "Skärgårdens Automater",
            "email": "front.desk@example.com",
            "organization_number": "5560000000",
        },
        "application_details": {"url": None, "email": None, "reference": None, "via_af": False},
        "occupation": {"concept_id": "abcd_efg_hij", "label": "Dataingenjör"},
        "occupation_field": {"concept_id": "apaJ_2ja_LuF", "label": "Data/IT"},
        "workplace_model": {"concept_id": "Vbpe_rGe_vCW", "label": "Hybridarbete"},
        "workplace_address": {
            "municipality": "Göteborg",
            "region": "Västra Götalands län",
            "country": "Sverige",
            "city": "GÖTEBORG",
        },
        "application_contacts": [],
        "removed": False,
        "timestamp": 1767000000000,
        **overrides,
    }


def public_ad(number: str = "27567", **overrides: str) -> str:
    """One in the feed of Valtiolle.fi or Kuntarekry, which write the ad as escaped HTML."""
    fields = {
        "jobtitle": "Data-analyytikko",
        "employmenttype": "Vakinainen",
        "jobdescription": (
            '<p class="lead">Meillä pääset rakentamaan majakoiden tilannekuvaa.</p><p>Sinulla on '
            "kokemusta Pythonista ja SQL:stä, ja osaat kertoa tuloksista myös niille, jotka eivät "
            "ole tilastojen ystäviä.</p>"
        ),
        "jobid": number,
        "location": "Helsinki, Vaasa",
        "organisation": "",
        "organisationalunit": "Majakkavirasto",
        "employmentduration": "1.3.2027 tai sopimuksen mukaan",
        "salary": "Tehtävän palkka on noin 4 200 €/kk.",
        "jobsalary": "",
        "contacts": "Lisätietoja antaa Aino Esimerkki, aino.esimerkki@example.com",
        "workremoteparamname": "Osittainen etätyömahdollisuus",
        "taskarea": "Tieto- ja viestintätekniikka (ICT)",
        "publicationtimestart": "2026-12-30T08:41:00+02:00",
        "publicationtimeend": "2027-01-18T16:15:00+02:00",
        "url": f"https://valtiolle.fi/en/jobs/data-analyytikko-{number}/",
        "employment": "Kokoaikatyö",
        "jobtype": "Työpaikka",
        **overrides,
    }
    rest = "".join(f"<{tag}>{escape(text)}</{tag}>" for tag, text in fields.items())
    return f"<job>{rest}</job>"


def public_feed(*ads: str) -> str:
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<jobs>{"".join(ads)}</jobs>'


def himalayas_job(slug: str = "data-engineer", **overrides: Any) -> dict[str, Any]:
    """One from the search."""
    page = f"https://himalayas.app/companies/fyrljus/jobs/{slug}"
    return {
        "title": "Data Engineer",
        "excerpt": "Fyrljus lights the way.",
        "companyName": "Fyrljus",
        "companySlug": "fyrljus",
        "companyLogo": "https://cdn.example.com/fyrljus.png",
        "employmentType": "Full Time",
        "minSalary": 81000,
        "maxSalary": 94000,
        "salaryPeriod": "annual",
        "currency": "EUR",
        "seniority": ["Senior"],
        "locationRestrictions": [],
        "timezoneRestrictions": [1, 2, 3],
        "categories": ["Data-Engineer"],
        "parentCategories": ["Data Science"],
        "description": (
            "<p>We keep the lights of the coast burning, and you build the pipelines that tell us "
            "which one goes out next.</p><p>You know Python, SQL and Airflow.</p>"
        ),
        "pubDate": 1798696088,
        "expiryDate": 1803880088,
        "applicationLink": f"{page}?utm_source=api",
        "guid": page,
        **overrides,
    }
