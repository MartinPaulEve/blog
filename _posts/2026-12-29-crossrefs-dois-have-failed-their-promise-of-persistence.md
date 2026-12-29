---
title: "Crossref's DOIs have failed their promise of persistence"
layout: post
date: 2026-12-29
doi: https://doi.org/10.59348/cgn22-za789
biron: https://eprints.bbk.ac.uk/id/eprint/58351/
kcworks: https://works.hcommons.org/records/88519-2fc14
roguescholar: https://rogue-scholar.org/records/dwz8a-59z62
atproto: at://did:plc:hnpt7ns2lecdujegbi6qkqqm/site.standard.document/3n5smftsxyp2l
smolpub: crossrefs-dois-have-failed-their-promise-of-persistence
categories:
- Open Access
- Scholarly Communications
- Digital Preservation
image:
  credit: "Brett Jordan on Unsplash"
  creditlink: "https://unsplash.com/@brett_jordan"
  feature: fail.jpg
  title: "Learn from failure"
references:
- https://doi.org/10.31274/jlsc.16288 # Eve, Digital Scholarly Journals Are Poorly Preserved, JLSC 2024
- title: 'Constructing your DOIs'
  type: TechArticle
  url: https://www.crossref.org/documentation/member-setup/constructing-your-dois/
  isPartOf:
    name: Crossref
    type: WebSite
    url: https://www.crossref.org/
- https://doi.org/10.64000/nbh4z-f9g04 # Eve, A Request for Comment - Automatic Digital Preservation and Self-Healing DOIs, Crossref Blog 2023
- author: Geoffrey Bilder
  date: 2026-12-29
  title: 'On the fragility of scholarly infrastructure [...] Sounds like the situation "self-healing DOIs" were designed for. [...] But apparently the project "wasn''t a strategic priority."'
  type: SocialMediaPosting
  url: https://bsky.app/profile/gbilder.com/post/3n5shjhulf22w
  isPartOf:
    name: Bluesky
    type: WebSite
    url: https://bsky.app/
- https://doi.org/10.1057/palcomms.2016.105 # Moore, Neylon, Eve, O'Donnell and Pattinson, Excellence R Us: university research and the fetishisation of excellence
- title: 'PKP Preservation Network'
  type: TechArticle
  url: https://docs.pkp.sfu.ca/pkp-pn/en/
  isPartOf:
    name: PKP Docs
    type: WebSite
    url: https://docs.pkp.sfu.ca/
- title: 'The Keepers'
  type: WebPage
  publisher: ISSN International Centre
  url: https://keepers.issn.org/keepers
  isPartOf:
    name: The Keepers Registry
    type: WebSite
    url: https://keepers.issn.org/
- author: Chris Marcum
  date: 2026-12-28
  title: 'The Scholarly Communication System Backend Is Unhealthy'
  type: BlogPosting
  url: https://www.chrismarcum.com/marcum-blog/2026/12/28/The-Backend-Is-Unhealthy.html
  isPartOf:
    name: Open Evidence
    type: Blog
    url: https://www.chrismarcum.com/marcum-blog/
atUri: "at://did:plc:hnpt7ns2lecdujegbi6qkqqm/site.standard.document/3n5smftsxyp2l"
---
The Springer outage reveals not only the weakness of publisher systems to the new infosec environment, but also **the total failure of the persistent identifier (PID) organisations to ensure the persistence of their links**. I have been howling for years that the persistence of DOIs only makes sense in the context of a preserved scholarly record, with fast failover. See, for example, my [article on the state of digital preservation](https://www.iastatedigitalpress.com/jlsc/article/id/16288/).

Organisations such as Crossref [promise DOIs that persistently resolve](https://www.crossref.org/documentation/member-setup/constructing-your-dois/). That doesn't mean permanently, but it does imply some level of continuity. They have nonetheless been continually encouraging more and more organisations to register DOIs for their content. 

Yet, when those publishers do not make adequate preservation provision, there is absolutely no penalty. It is in Crossref's member obligations that publishers preserve their material in known archives:

> The Member shall use best efforts to contract with a third-party archive or other content host (an "Archive") (a list of which can be found here) for such Archive to preserve the Member's Content and, in the event that the Member ceases to host the Member's Content, to make such Content available for persistent linking. The Member hereby authorizes Crossref, solely in the event an Archive becomes the primary location of the Member's Content, to contract directly with such Archive for the purpose of ensuring the persistence of links to such Content. The Member agrees that, in the event that the Content permanently ceases to be maintained by the Member, Crossref is entitled to redirect Identifiers to an Archive or a "Defunct DOI" page hosted by Crossref.

But Crossref does not enforce this in any way. Also note that the DOI can be redirected to a "defunct DOI" page, which hardly screams of persistence.

**When [I proposed and started working on a project](https://doi.org/10.64000/nbh4z-f9g04) at Crossref that would have automatically preserved material that was not in an archive already and registered it as part of a DOI (so that multiple resolution could be enabled), Crossref management shut down the project, saying that it "[wasn't a strategic priority](https://bsky.app/profile/gbilder.com/post/3n5shjhulf22w)". Then they closed the entire Labs/Research department in which I worked.**

It has now got to the point where [people such as Curt Rice](https://lnkd.in/p/eYp3dshf) are asking: "How could we develop the DOI infrastructure so that it facilitates access to copies of an article on several platforms"? They are basically asking for exactly the project that I was working on.

These are the people who are managing the system of millions of links that now appear in scholarly publications **on the promise that they will be persistent**. We've just seen the first major prolonged outage of a major dominant academic publisher, and the DOI system totally failed. Our highly-cited work on the concept of "Excellence" in higher education research, for example? [Dead in the water right now](https://dx.doi.org/10.1057/palcomms.2016.105).

Fortunately, a senior management figure at Crossref, Ginny Hendricks stepped in on LinkedIn to provide some suggestions:

> Were this a permanent outage, SN may have asked Crossref to redirect all their DOIs to the CLOCKSS copies (we do that for members when they disappear, **if they have preservation in place**). For smaller journals that are likely on OJS, the best option is the PKP Preservation Network (https://docs.pkp.sfu.ca/pkp-pn/en/) and/or Internet Archive. The Keepers Registry lists many good options, but it probably needs to include more global options (https://keepers.issn.org/keepers). National Libraries can play a key role here too

Here is a senior figure at Crossref basically admitting that they issue DOIs to publishers who may not have preservation in place. So how do they plan to make those links persistent?

But [as Chris Marcum notes](https://www.chrismarcum.com/marcum-blog/2026/12/28/The-Backend-Is-Unhealthy.html):

> Portico’s [criteria for a trigger event] include a catastrophic failure of the publisher’s platform lasting longer than 90 days. At CLOCKSS, content stays hidden until the board decides that a trigger has occurred.

These are absurdly long periods for a trigger event when people cannot read scholarly and research material. Academics will still be beholden to their grant deadlines, for instance, on deliverables, yet they cannot read the secondary literature of which supposedly Springer is a guardian, and to which **the DOI system is supposed to provide a persistent gateway**.

I have done everything I can to try to get Crossref to understand that their promise of persistence means nothing without preservation. They are more interested in a nebulous idea of a "research nexus" (whatever that means), collecting metadata (an important task for sure), and in a vague notion of community and care that supposedly permeates their work.

Disclosure: I worked at Crossref as Principal Research Developer from 2023-2024.