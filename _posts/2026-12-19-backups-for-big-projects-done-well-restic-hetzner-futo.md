---
title: "Backups for big projects done well?: restic + hetzner = FUTO Backup"
layout: post
date: 2026-12-19
modified: 2026-12-21
last_modified_at: 2026-12-21
doi: https://doi.org/10.59348/y112t-bfk54
roguescholar: https://rogue-scholar.org/records/79vrz-xx829
atproto: at://did:plc:hnpt7ns2lecdujegbi6qkqqm/site.standard.document/3n4zuk3n6m22w
categories:
- Scholarly Communications
- Publishing Technology
- Digital Preservation
image:
  credit: "Photo by benjamin lehman on Unsplash"
  creditlink: "https://unsplash.com/@abject"
  feature: benjamin-lehman-GNyjCePVRs8-unsplash.jpg
  title: "Hard drives a-spinnin'"
references:
- author: Kathleen Fitzpatrick
  date: 2026-10-09
  title: 'In the Wake'
  type: BlogPosting
  url: https://about.hcommons.org/2026/10/09/in-the-wake/
  isPartOf:
    name: About Knowledge Commons
    type: Blog
    url: https://about.hcommons.org/
- title: 'restic: Backups done right!'
  type: WebSite
  url: https://restic.net/
- title: 'Dedicated Servers, Cloud & Hosting from Germany'
  type: WebSite
  publisher: Hetzner
  url: https://www.hetzner.com/
- title: 'Immich'
  type: WebSite
  url: https://immich.app/
- date: 2026-12-18
  title: 'Release v4.0.0 · immich-app/immich'
  type: SoftwareSourceCode
  url: https://github.com/immich-app/immich/releases/tag/v4.0.0
  isPartOf:
    name: GitHub
    type: WebSite
    url: https://github.com/
- title: 'FUTO Backups'
  type: WebSite
  publisher: FUTO
  url: https://backups.futo.cloud/
- title: 'GitHub - futo-org/backups'
  type: SoftwareSourceCode
  url: https://github.com/futo-org/backups
  isPartOf:
    name: GitHub
    type: WebSite
    url: https://github.com/
- title: 'Set up a Linux server'
  type: TechArticle
  url: https://docs.futo.cloud/getting-started/linux-server
  isPartOf:
    name: FUTO Backups Docs
    type: WebSite
    url: https://docs.futo.cloud/
- title: 'Join the beta'
  type: TechArticle
  url: https://docs.futo.cloud/getting-started/beta
  isPartOf:
    name: FUTO Backups Docs
    type: WebSite
    url: https://docs.futo.cloud/
- title: 'Set up the standalone container'
  type: TechArticle
  url: https://docs.futo.cloud/getting-started/standalone
  isPartOf:
    name: FUTO Backups Docs
    type: WebSite
    url: https://docs.futo.cloud/
- title: 'Set up on Windows'
  type: TechArticle
  url: https://docs.futo.cloud/getting-started/windows
  isPartOf:
    name: FUTO Backups Docs
    type: WebSite
    url: https://docs.futo.cloud/
- title: 'Set up on a Mac'
  type: TechArticle
  url: https://docs.futo.cloud/getting-started/mac
  isPartOf:
    name: FUTO Backups Docs
    type: WebSite
    url: https://docs.futo.cloud/
atUri: "at://did:plc:hnpt7ns2lecdujegbi6qkqqm/site.standard.document/3n4zuk3n6m22w"
kcworks: https://works.hcommons.org/records/ax4n8-sgy10
biron: https://eprints.bbk.ac.uk/id/eprint/58345/
smolpub: backups-for-big-projects-done-well-restic-hetzner-futo
---
When we had [a security breach at Knowledge Commons](https://about.hcommons.org/2026/10/09/in-the-wake/) earlier this year, the immediate priority was to remediate the vulnerability and get the site back online. The next priority was to ensure and cement the widespread geo-redundancy of our backups. To that end, I built a tool using [restic](https://restic.net/) as the foundation and using [Hetzner](https://www.hetzner.com/) as the server infrastructure.

Then, when upgrading [Immich](https://immich.app/) on my personal systems to [v.4.0.0](https://github.com/immich-app/immich/releases/tag/v4.0.0) this morning I was given the backup option of "FUTO". I was curious and so went off to do some reading. [FUTO Backups](https://backups.futo.cloud/) is in open beta with first-class for Immich support. But they have basically done **exactly** what I was building. It's restic-based (as was my build), using Hetzner servers in the EU (as was my build). It's looks like EXACTLY what I/we want at work (and play).

So, of course, a central question is cost. I think it's not bad: $3 per month for built-in 500GB. Then it's $6.50/month per extra terabyte.

<img src="/images/futo1.png" alt="Pricing at Futo Backup showing $3 for 500GB and then $6.50 per TB thereafter" style="max-width:100%;"/>

Storage is good (they are using Hetzner, just as I was going to):

<img src="/images/futo2.png" alt="Storage at Futo Backup, showing Stored in the EU, end-to-end encrypted, an open beta, and a link to the helps docs" style="max-width:100%;"/>

Speed is definitely good (though I think this may have been within the same data center for my Immich test):

<img src="/images/futo3.png" alt="Speed at Futo Backup, showing 921Mbps" style="max-width:100%;"/>

It's [all open-source](https://github.com/futo-org/backups) so you can see the restic and Hetzner links in the codebase. See, for just one instance, `packages/yucca-api/src/repositories/topology.repository.spec.ts`:

```typescript
  sites: [
    {
      code: 'father',
      display_name: 'Hetzner Falkenstein-1',
      description: 'Located in Falkenstein, Germany',
      rest_url: 'https://rest.htz-fsn1.backups.futo.cloud',
      default_cluster: 'father-spice',
    ...
```

And it [looks pretty easy to setup on a Linux server](https://docs.futo.cloud/getting-started/linux-server).

So I think:

- Setup a very small, totally low-powered EC2 box to run the backups. The box needs systemd and glibc.
- s3fs mount everything we need to backup into a structure on that device (including Works and WordPress etc.). So basically build a structure that has all of our stuff to backup in it. 
- - We'd need to test how this wrapper/restic will navigate mount-points and symlink traversal. Also, whether using s3fs within the backup structure incurs outsized transactional costs in listing, checksums, comparison etc.
- Setup the FUTO backup client (on a Debian system, literally just: sudo apt install futo-backups-cli futo-backups-helper)
- Get a FUTO account: [Join the beta](https://docs.futo.cloud/getting-started/beta).
- Link the backup system to the local backup structure, including the mount points that point to S3. [Set up a Linux server](https://docs.futo.cloud/getting-started/linux-server).
- Then setup the scheduled backup -- which the tool seems to support itself, rather than needing to fiddle in cron.

We could even [just run it in a docker container](https://docs.futo.cloud/getting-started/standalone), mounting what we want inside. It really does look too-good-to-be-true.

But what I really like about this tool is that it is a wrapper for what we want to do around the tools we have wanted to use. And they manage the bridge between the infrastructure at Hetzner and the internal tooling of restic in a multi-tenant environment. It's restic (which is quite easy in the first place) made easy. In the event that they don't exit beta or shutdown in future, we can pull the backups and re-site them, or rework their multi-tenant orchestration component into one specific for our needs.

Anyway, I'll be having a go... There are also, I should note, [Windows](https://docs.futo.cloud/getting-started/windows) and [Mac](https://docs.futo.cloud/getting-started/mac) clients, so this could work as a backup solution for individual researchers. That's with backup on people's projects, PhDs etc. being among the things that scare me most. I try to talk to all my PhD students, early on, to advise that they need automatic backup, but I do not know how many really set this up. They get away with it, often. But there will be one, one-day, who did not and has to start again...