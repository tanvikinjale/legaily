"""Built-in common draft templates.

WHY THESE ARE BUNDLED IN CODE: the existing template list comes from
Firebase Storage (`templates/` prefix), which means it is empty unless
someone uploads files, and needs real Admin SDK credentials to read. These
ship with the app so the Drafts editor is useful out of the box; the Storage
library and a user's own saved templates sit alongside them, not instead.

FORMATTING MARKUP — convertFile's DOCX branch understands three markers
(app/drafts/service.py `_parse_formatted_content`):
    **bold**        paired
    __underline__   paired
    ==centred       centres the line; closing the pair is optional

These templates were originally written with the centre marker left open
because a closed `==...==` pair used to delete the text between the markers.
That parser bug has since been fixed, and both spellings now behave
identically — the open form is kept here only because it reads more cleanly
for a whole-line heading. Closing it is fine.

Placeholders are written as [SQUARE BRACKETS] so they're obvious on screen
and easy to find-and-replace. These are starting points, not legal advice,
and the UI says so.
"""
from typing import List

COMMON_TEMPLATES: List[dict] = [
    {
        "id": "legal-notice",
        "name": "Legal Notice (Demand)",
        "category": "Notices",
        "description": "General-purpose demand notice sent before litigation.",
        "content": """==LEGAL NOTICE

**Date:** [DATE]

**To,**
[NAME OF ADDRESSEE]
[ADDRESS]

**Through:** [ADVOCATE NAME], Advocate
[OFFICE ADDRESS]

**Subject:** Legal notice for [BRIEF SUBJECT]

Sir/Madam,

Under instructions from and on behalf of my client, [CLIENT NAME], resident of [CLIENT ADDRESS], I hereby serve upon you the following legal notice:

1. That my client [STATE THE BACKGROUND AND RELATIONSHIP BETWEEN THE PARTIES].

2. That on [DATE OF INCIDENT], [STATE WHAT HAPPENED, WITH DATES AND AMOUNTS].

3. That despite repeated requests and reminders dated [DATES], you have failed and neglected to [STATE THE OBLIGATION NOT PERFORMED].

4. That your aforesaid acts have caused my client loss, injury and mental agony.

I therefore call upon you to [STATE THE RELIEF DEMANDED, e.g. pay a sum of Rs. [AMOUNT] together with interest] within **[NUMBER] days** of receipt of this notice, failing which my client shall be constrained to initiate appropriate civil and/or criminal proceedings against you at your entire risk as to costs and consequences.

A copy of this notice is retained in my office for record and further necessary action.

[ADVOCATE NAME]
Advocate
[ENROLMENT NUMBER]""",
    },
    {
        "id": "cheque-bounce-notice",
        "name": "Cheque Bounce Notice (S.138 NI Act)",
        "category": "Notices",
        "description": "Statutory demand notice after dishonour of a cheque. Must be sent within 30 days of the bank memo.",
        "content": """==LEGAL NOTICE UNDER SECTION 138 OF THE NEGOTIABLE INSTRUMENTS ACT, 1881

**Date:** [DATE]

**To,**
[DRAWER NAME]
[ADDRESS]

Sir/Madam,

Under instructions from my client, [PAYEE NAME], I serve upon you the following notice:

1. That you issued cheque bearing No. **[CHEQUE NUMBER]** dated **[CHEQUE DATE]** for Rs. **[AMOUNT]** (Rupees [AMOUNT IN WORDS] only) drawn on [BANK NAME], [BRANCH], in discharge of a legally enforceable debt, namely [STATE THE UNDERLYING LIABILITY].

2. That the said cheque was presented for encashment on [PRESENTATION DATE] and was returned unpaid by the bank vide memo dated **[MEMO DATE]** with the endorsement "**[REASON FOR DISHONOUR]**".

3. That the dishonour of the said cheque constitutes an offence punishable under Section 138 of the Negotiable Instruments Act, 1881.

You are hereby called upon to pay the said sum of Rs. [AMOUNT] to my client within **15 (fifteen) days** from the receipt of this notice, failing which my client shall institute criminal proceedings under Section 138 of the Negotiable Instruments Act, 1881 against you, entirely at your risk as to costs and consequences.

[ADVOCATE NAME]
Advocate""",
    },
    {
        "id": "general-affidavit",
        "name": "Affidavit (General)",
        "category": "Court filings",
        "description": "Standard sworn affidavit with verification clause.",
        "content": """==IN THE COURT OF [COURT NAME], [PLACE]

==[CASE TYPE] No. [NUMBER] of [YEAR]

**IN THE MATTER OF:**

[PETITIONER NAME]                                            ... Petitioner

**VERSUS**

[RESPONDENT NAME]                                            ... Respondent

==AFFIDAVIT

I, [DEPONENT NAME], aged about [AGE] years, son/daughter/wife of [PARENT OR SPOUSE NAME], resident of [FULL ADDRESS], do hereby solemnly affirm and state on oath as under:

1. That I am the [PETITIONER/RESPONDENT/AUTHORISED REPRESENTATIVE] in the above-noted matter and am well acquainted with the facts and circumstances of the case, and am competent to swear this affidavit.

2. That [STATE THE FACTS, ONE PARAGRAPH PER FACT].

3. That [CONTINUE AS REQUIRED].

==VERIFICATION

I, the above-named deponent, do hereby verify that the contents of paragraphs 1 to [LAST PARAGRAPH NUMBER] of this affidavit are true and correct to my knowledge, no part of it is false and nothing material has been concealed therefrom.

Verified at [PLACE] on this [DAY] day of [MONTH], [YEAR].

                                                            **DEPONENT**""",
    },
    {
        "id": "bail-application",
        "name": "Bail Application",
        "category": "Court filings",
        "description": "Regular bail application under Section 439 CrPC / 483 BNSS.",
        "content": """==IN THE COURT OF [COURT NAME], [PLACE]

==BAIL APPLICATION No. ______ of [YEAR]

**IN THE MATTER OF:**

[APPLICANT NAME]                                            ... Applicant/Accused

**VERSUS**

State of [STATE]                                            ... Respondent

**FIR No.:** [FIR NUMBER]
**Police Station:** [POLICE STATION]
**Under Sections:** [SECTIONS]

==APPLICATION FOR GRANT OF REGULAR BAIL

**MOST RESPECTFULLY SHOWETH:**

1. That the applicant is a law-abiding citizen of India, aged [AGE] years, residing at [ADDRESS], and has been falsely implicated in the present case.

2. That the applicant was arrested on [DATE OF ARREST] and has been in judicial custody since [DATE].

3. That the applicant has not committed the alleged offence, and the allegations levelled against the applicant are false, frivolous and motivated.

4. That the investigation in the present matter is [COMPLETE / SUBSTANTIALLY COMPLETE] and the applicant is no longer required for custodial interrogation.

5. That the applicant has deep roots in society and there is no likelihood of the applicant absconding or fleeing from justice.

6. That the applicant undertakes not to tamper with the evidence or influence any witness in any manner whatsoever.

7. That the applicant has no previous criminal antecedents. [OR: STATE ANTECEDENTS.]

**PRAYER**

It is therefore most respectfully prayed that this Hon'ble Court may be pleased to release the applicant on bail on such terms and conditions as this Hon'ble Court may deem fit and proper in the interest of justice.

Place: [PLACE]
Date: [DATE]

                                                    **[ADVOCATE NAME]**
                                                    Counsel for the Applicant""",
    },
    {
        "id": "rental-agreement",
        "name": "Rent / Lease Agreement",
        "category": "Agreements",
        "description": "Residential leave-and-licence agreement between landlord and tenant.",
        "content": """==RENT AGREEMENT

This Rent Agreement is made at [PLACE] on this [DAY] day of [MONTH], [YEAR].

**BETWEEN**

[LANDLORD NAME], son/daughter/wife of [PARENT NAME], resident of [ADDRESS], hereinafter referred to as the "**LESSOR/LANDLORD**" (which expression shall include his/her heirs, legal representatives and assigns) of the **FIRST PART**;

**AND**

[TENANT NAME], son/daughter/wife of [PARENT NAME], resident of [ADDRESS], hereinafter referred to as the "**LESSEE/TENANT**" of the **SECOND PART**.

**WHEREAS** the Landlord is the absolute owner of the premises situated at [FULL PROPERTY ADDRESS] (hereinafter the "Premises"), and has agreed to let out the same to the Tenant on the terms set out below.

==NOW THIS AGREEMENT WITNESSETH AS UNDER:

1. **Term.** The tenancy shall be for a period of [NUMBER] months commencing from [START DATE] and ending on [END DATE].

2. **Rent.** The Tenant shall pay a monthly rent of Rs. [AMOUNT] (Rupees [AMOUNT IN WORDS] only), payable in advance on or before the [DAY] day of each English calendar month.

3. **Security deposit.** The Tenant has paid Rs. [AMOUNT] as an interest-free refundable security deposit, refundable at the end of the tenancy after deducting arrears of rent and the cost of damage, if any.

4. **Use.** The Premises shall be used for [RESIDENTIAL/COMMERCIAL] purposes only and shall not be sublet, assigned or parted with without the prior written consent of the Landlord.

5. **Utilities.** Electricity, water and other utility charges shall be borne by the [TENANT/LANDLORD] as per actual meter readings.

6. **Maintenance.** Day-to-day minor repairs shall be borne by the Tenant. Major structural repairs shall be the responsibility of the Landlord.

7. **Termination.** Either party may terminate this Agreement by giving [NUMBER] months' written notice to the other.

8. **Inspection.** The Landlord may inspect the Premises after giving reasonable prior notice to the Tenant.

**IN WITNESS WHEREOF** the parties have set their hands on the day, month and year first above written.

**LANDLORD**                                                **TENANT**

**WITNESSES:**
1. [NAME AND ADDRESS]
2. [NAME AND ADDRESS]""",
    },
    {
        "id": "power-of-attorney",
        "name": "Special Power of Attorney",
        "category": "Agreements",
        "description": "Authorises a named person to act on the executant's behalf for a specific purpose.",
        "content": """==SPECIAL POWER OF ATTORNEY

**KNOW ALL MEN BY THESE PRESENTS** that I, [EXECUTANT NAME], son/daughter/wife of [PARENT NAME], aged about [AGE] years, resident of [FULL ADDRESS], do hereby nominate, constitute and appoint [ATTORNEY NAME], son/daughter/wife of [PARENT NAME], resident of [FULL ADDRESS], as my true and lawful attorney (hereinafter the "Attorney"), to do the following acts, deeds and things on my behalf:

1. To [STATE THE SPECIFIC PURPOSE, e.g. appear before the office of the Sub-Registrar, [PLACE], and present for registration the sale deed in respect of the property described below].

2. To sign, execute, present and admit execution of all such documents, applications and undertakings as may be necessary for the purpose stated above.

3. To appear before and represent me before [AUTHORITY/COURT NAME] in connection with the above.

4. To receive and give valid receipts for any sums payable to me in connection with the above.

**DESCRIPTION OF PROPERTY / SUBJECT MATTER:**
[DESCRIPTION]

**AND I HEREBY AGREE** to ratify and confirm all lawful acts done by my said Attorney by virtue of these presents.

This Power of Attorney is valid until [EXPIRY DATE / until revoked in writing].

**IN WITNESS WHEREOF** I have signed this deed at [PLACE] on this [DAY] day of [MONTH], [YEAR].

                                                    **EXECUTANT**

**Accepted by the Attorney:**

                                                    **ATTORNEY**

**WITNESSES:**
1. [NAME AND ADDRESS]
2. [NAME AND ADDRESS]""",
    },
    {
        "id": "consumer-complaint",
        "name": "Consumer Complaint",
        "category": "Court filings",
        "description": "Complaint before a District Consumer Disputes Redressal Commission.",
        "content": """==BEFORE THE DISTRICT CONSUMER DISPUTES REDRESSAL COMMISSION, [DISTRICT]

==COMPLAINT No. ______ of [YEAR]

**IN THE MATTER OF:**

[COMPLAINANT NAME], aged [AGE], resident of [ADDRESS]          ... Complainant

**VERSUS**

[OPPOSITE PARTY NAME], having its office at [ADDRESS]          ... Opposite Party

==COMPLAINT UNDER SECTION 35 OF THE CONSUMER PROTECTION ACT, 2019

**MOST RESPECTFULLY SHOWETH:**

1. That the Complainant is a consumer within the meaning of Section 2(7) of the Consumer Protection Act, 2019, having availed the services of / purchased goods from the Opposite Party for consideration.

2. That on [DATE], the Complainant purchased/availed [DESCRIBE GOODS OR SERVICES] from the Opposite Party for a consideration of Rs. [AMOUNT], vide invoice/receipt No. [NUMBER] dated [DATE].

3. That [DESCRIBE THE DEFECT IN THE GOODS OR THE DEFICIENCY IN SERVICE, WITH DATES].

4. That the Complainant approached the Opposite Party on [DATES] and requested [REPLACEMENT/REFUND/RECTIFICATION], but the Opposite Party failed and neglected to redress the grievance.

5. That the aforesaid acts amount to a deficiency in service and unfair trade practice on the part of the Opposite Party, causing the Complainant financial loss and mental agony.

6. That the cause of action arose on [DATE] and continues, and this Hon'ble Commission has territorial and pecuniary jurisdiction to entertain this complaint.

**PRAYER**

It is therefore prayed that this Hon'ble Commission may be pleased to:
a) Direct the Opposite Party to [REFUND Rs. [AMOUNT] / REPLACE THE GOODS / RECTIFY THE DEFICIENCY];
b) Award Rs. [AMOUNT] as compensation for mental agony and harassment;
c) Award Rs. [AMOUNT] towards the cost of litigation;
d) Pass any other order this Hon'ble Commission deems fit in the interest of justice.

Place: [PLACE]
Date: [DATE]

                                                    **COMPLAINANT**""",
    },
    {
        "id": "rti-application",
        "name": "RTI Application",
        "category": "Applications",
        "description": "Request for information under the Right to Information Act, 2005.",
        "content": """==APPLICATION UNDER THE RIGHT TO INFORMATION ACT, 2005

**To,**
The Public Information Officer
[NAME OF PUBLIC AUTHORITY]
[ADDRESS]

**Date:** [DATE]

**Subject:** Request for information under Section 6(1) of the Right to Information Act, 2005

Sir/Madam,

I request the following information under the Right to Information Act, 2005:

**Particulars of the applicant**
Name: [FULL NAME]
Address: [FULL ADDRESS]
Contact number: [PHONE]
Email: [EMAIL]

**Information sought**

1. [SPECIFIC QUESTION — be precise and ask for documents by description, not opinions.]

2. [SPECIFIC QUESTION]

3. Certified copies of [DOCUMENT DESCRIPTION] for the period [FROM DATE] to [TO DATE].

**Period to which the information relates:** [PERIOD]

I have paid the prescribed application fee of Rs. 10 by way of [IPO / DD / court fee stamp / online payment], details: [PAYMENT DETAILS].

[OPTIONAL: I belong to the Below Poverty Line category and am therefore exempt from payment of fees. A copy of my BPL certificate is enclosed.]

Kindly provide the information within 30 days as required under Section 7(1) of the Act. If any part of this request is denied, please state the reasons and the provisions relied upon, along with the particulars of the First Appellate Authority.

Yours faithfully,

[NAME]""",
    },
    {
        "id": "vakalatnama",
        "name": "Vakalatnama",
        "category": "Court filings",
        "description": "Authorises an advocate to appear and act for a party.",
        "content": """==IN THE COURT OF [COURT NAME], [PLACE]

==[CASE TYPE] No. [NUMBER] of [YEAR]

[PARTY NAME]                                                ... [Plaintiff/Petitioner]

**VERSUS**

[OPPOSITE PARTY NAME]                                       ... [Defendant/Respondent]

==VAKALATNAMA

I/We, [CLIENT NAME], the [PLAINTIFF/DEFENDANT/PETITIONER/RESPONDENT] in the above-noted case, do hereby appoint and retain [ADVOCATE NAME], Advocate, Enrolment No. [ENROLMENT NUMBER], to appear, plead and act for me/us in the above-noted case, and to do all or any of the following acts:

1. To appear, act and plead in the said case in this Court, or in any other court to which the same may be transferred.

2. To sign, verify, present and file pleadings, applications, appeals, affidavits and other documents.

3. To receive money, documents and papers on my/our behalf and to grant valid receipts for the same.

4. To compromise, withdraw or refer the matter to arbitration, subject to my/our written instructions.

5. To engage or appoint any other advocate or counsel, with authority to exercise all or any of the powers hereby conferred.

I/We agree to ratify all acts lawfully done by the said Advocate by virtue of this authority, and undertake not to hold the said Advocate responsible for any consequence arising out of my/our absence or default.

Dated this [DAY] day of [MONTH], [YEAR].

                                                    **CLIENT (Signature)**

**Accepted:**

                                                    **[ADVOCATE NAME]**
                                                    Advocate""",
    },
]
