{# Data dictionary: one definition per column name, reused by every model that has the column. #}

{% docs complaint_id %}The CFPB's identifier for the complaint. Stable across snapshots.{% enddocs %}

{% docs snapshot_date %}A snapshot is one stored copy of the CFPB bulk file. This is the snapshot the row comes from, dated with the day the CFPB last changed the file (its Last-Modified date), for live downloads and Internet Archive copies alike.{% enddocs %}

{% docs date_received %}The day the CFPB received the complaint, as a UTC date (the CFPB's own convention: the bulk file and the API agree on it).{% enddocs %}

{% docs date_sent_to_company %}The day the CFPB sent the complaint to the company.{% enddocs %}

{% docs days_to_company %}Days from the CFPB receiving the complaint to sending it to the company.{% enddocs %}

{% docs product %}The product the consumer named, in the CFPB's wording at the time it was filed. The CFPB renamed products several times; see product_family for a stable grouping.{% enddocs %}

{% docs sub_product %}The more specific product, when the form asked for one. Null when not given.{% enddocs %}

{% docs issue %}The problem the consumer described, from the CFPB's list for that product.{% enddocs %}

{% docs sub_issue %}The more specific problem, when given. Null otherwise.{% enddocs %}

{% docs company %}The company named in the complaint, as the CFPB publishes it.{% enddocs %}

{% docs company_name %}The company's name as the CFPB publishes it (one row per distinct name).{% enddocs %}

{% docs company_key %}Surrogate key for the company: an MD5 hash of its published name.{% enddocs %}

{% docs product_key %}Surrogate key for the product: an MD5 hash of its published name.{% enddocs %}

{% docs product_family %}A stable grouping of products across the CFPB's four taxonomy eras (for example "Credit reporting" for every name the credit-report product has had). Defined in the product_families seed.{% enddocs %}

{% docs taxonomy_era %}The years the CFPB used this product name, such as 2017-2023.{% enddocs %}

{% docs is_credit_bureau %}True for Equifax, Experian and TransUnion, which receive most complaints and are charted separately.{% enddocs %}

{% docs state %}The consumer's state or territory (two letters). Null when not given.{% enddocs %}

{% docs zip5 %}The consumer's five-digit ZIP code when the CFPB publishes it in full.{% enddocs %}

{% docs zip3 %}The first three digits of the consumer's ZIP code. The CFPB publishes only these for small areas, to protect privacy.{% enddocs %}

{% docs tags %}CFPB tags as published, such as "Older American" or "Servicemember". Null when none.{% enddocs %}

{% docs is_older_american %}True when the complaint is tagged "Older American" (the consumer is 62 or older).{% enddocs %}

{% docs is_servicemember %}True when the complaint is tagged "Servicemember" (active duty, veteran or family).{% enddocs %}

{% docs submitted_via %}How the complaint reached the CFPB: web, phone, referral, postal mail, email or fax.{% enddocs %}

{% docs company_response %}The company's response as the CFPB records it, such as "Closed with explanation", "Closed with monetary relief" or "In progress".{% enddocs %}

{% docs company_public_response %}The company's optional public statement, chosen from a CFPB list. Null when it gave none.{% enddocs %}

{% docs is_in_progress %}True while the company's response is still "In progress".{% enddocs %}

{% docs is_closed_with_relief %}True when the company closed the complaint with monetary or non-monetary relief.{% enddocs %}

{% docs is_timely %}True when the company responded within the CFPB's time limit (15 days for an initial response).{% enddocs %}

{% docs version_hash %}Fingerprint (MD5) of every field that can change after publication. Two versions of a complaint differ exactly when this differs.{% enddocs %}

{% docs valid_from %}First snapshot that showed this version of the complaint.{% enddocs %}

{% docs valid_to %}Snapshot that first showed a different version. Null while this version is current.{% enddocs %}

{% docs version %}1 for the first version Grumble saw, then counting up.{% enddocs %}

{% docs last_seen %}The newest snapshot that contained the complaint.{% enddocs %}

{% docs _model_checksum %}A checksum of the SQL that built the table. The build reuses the table unchanged when no new copy of the bulk file arrived and this checksum still matches the model's code; otherwise it rebuilds it (macros/reuse_history.sql).{% enddocs %}

{% docs is_removed %}True when the complaint is missing from the newest snapshot. The public data does not say why.{% enddocs %}

{% docs from_snapshot %}The earlier snapshot of a consecutive pair.{% enddocs %}

{% docs to_snapshot %}The later snapshot of a consecutive pair.{% enddocs %}

{% docs from_response %}The company's response in the earlier snapshot.{% enddocs %}

{% docs to_response %}The company's response in the later snapshot.{% enddocs %}

{% docs complaints %}Number of complaints.{% enddocs %}

{% docs added %}Complaints in the later snapshot that were not in the earlier one.{% enddocs %}

{% docs removed %}Complaints in the earlier snapshot that are missing from the later one.{% enddocs %}

{% docs changed %}Complaints in both snapshots whose fingerprint (version_hash) differs.{% enddocs %}

{% docs response_changed %}Complaints in both snapshots whose company response differs.{% enddocs %}

{% docs recategorized %}Complaints in both snapshots whose product or issue differs.{% enddocs %}

{% docs company_changed %}Complaints in both snapshots now attributed to a different company name.{% enddocs %}

{% docs unchanged %}Complaints in both snapshots with an identical fingerprint.{% enddocs %}

{% docs month_start %}First day of the month.{% enddocs %}

{% docs timely %}Complaints in the group that got a timely response.{% enddocs %}

{% docs closed_with_relief %}Complaints in the group closed with monetary or non-monetary relief.{% enddocs %}

{% docs first_complaint_date %}The earliest date_received for the company.{% enddocs %}

{% docs last_complaint_date %}The latest date_received for the company.{% enddocs %}

{% docs complaints_all_time %}Every complaint against the company in the newest snapshot.{% enddocs %}

{% docs date_day %}The calendar day (one row per day from the first complaint to the snapshot date).{% enddocs %}

{% docs year %}Calendar year.{% enddocs %}

{% docs quarter %}Calendar quarter, 1 to 4.{% enddocs %}

{% docs month %}Calendar month, 1 to 12.{% enddocs %}

{% docs week_start %}The Monday that starts the day's week.{% enddocs %}


{# The daily API pull #}

{% docs received_at %}The moment the CFPB received the complaint (UTC). Only the API publishes the time of day; the bulk file has the date only.{% enddocs %}

{% docs received_at_eastern %}received_at in US Eastern time, the CFPB's own time zone, for time-of-day patterns.{% enddocs %}

{% docs pulled_at %}When the API pull that last updated this row ran.{% enddocs %}

{% docs in_both %}Complaints received that day found in both the API pull and the same-day check copy of the bulk file.{% enddocs %}

{% docs api_only %}Complaints in the API pull but not in the bulk file. Expected zero; a few can appear if a complaint was added between the two downloads.{% enddocs %}

{% docs bulk_only %}Complaints in the bulk file but not in the API pull. Expected zero; a few can appear if a complaint was withdrawn between the two downloads.{% enddocs %}

{% docs date_mismatch %}Complaints whose received date differs between the two sources. Must be zero: anything else means a time-zone bug.{% enddocs %}

{% docs response_differs %}Complaints whose company response differs between the two sources, usually because the company responded between the two downloads.{% enddocs %}

{% docs weekday %}Day of the week, 1 = Monday to 7 = Sunday (ISO 8601), the same numbering in every table. In the arrival tables it is the weekday in US Eastern time.{% enddocs %}

{% docs hour_eastern %}Hour of the day in US Eastern time, 0 to 23.{% enddocs %}

{% docs weekdays_in_window %}How many whole days with this weekday the API pull's window contains.{% enddocs %}

{% docs per_day %}Average complaints in this hour on this weekday: complaints divided by weekdays_in_window.{% enddocs %}
