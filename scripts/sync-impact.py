#!/usr/bin/env python3
"""
Build the open source figures and lists shown on noruzzaman.com from GitHub.

Writes data/impact.json. The update-impact workflow runs this every week, and
noruzzaman.com reads the result, so no number on the site is typed by hand.

Usage:
    python3 scripts/sync-impact.py

Needs the GitHub CLI, signed in (gh auth status).
"""
import datetime
import json
import os
import re
import subprocess
import sys

USER = 'noruzzamans'
PROPS_NAME = 'noruzzaman'
TYPESCRIPT_ISSUE = 67691
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT = os.path.join(ROOT, 'data', 'impact.json')
OTHERS_WORK = f'-user:{USER} -org:boom-devs'

WP, WOO, WIDER = 'wordpress', 'woocommerce', 'wider'

# Keep in step with the repository list in README.md. A project
# appears on the site once it has a merged pull request.
PROJECTS = [
    ('WordPress/gutenberg', 'Gutenberg', WP, 'The WordPress block editor and site editor.'),
    ('WordPress/ai', 'WordPress AI', WP, 'The official WordPress AI plugin.'),
    ('WordPress/presence-api', 'Presence API', WP, 'Shows who is online and editing in WordPress.'),
    ('WordPress/ipsum', 'Ipsum theme', WP, 'A default block theme for WordPress.'),
    ('WordPress/plugin-check', 'Plugin Check', WP, 'Checks plugins against the WordPress.org requirements.'),
    ('WordPress/sqlite-database-integration', 'SQLite Database Integration', WP, 'Runs WordPress on SQLite instead of MySQL.'),
    ('WordPress/ai-provider-for-google', 'AI Provider for Google', WP, 'Connects WordPress AI to Google Gemini.'),
    ('WordPress/ai-provider-for-openai', 'AI Provider for OpenAI', WP, 'Connects WordPress AI to OpenAI.'),
    ('WordPress/ai-provider-for-anthropic', 'AI Provider for Anthropic', WP, 'Connects WordPress AI to Anthropic.'),
    ('WordPress/two-factor', 'Two Factor', WP, 'Two-factor sign-in for WordPress.'),
    ('WordPress/smtp', 'SMTP', WP, 'Sends WordPress email through an SMTP server.'),
    ('WordPress/wp-events-dashboard', 'WP Events Dashboard', WP, 'Tracks WordPress community events.'),
    ('WordPress/php-ai-client', 'PHP AI Client', WP, 'A PHP client for AI providers.'),
    ('WordPress/mcp-adapter', 'MCP Adapter', WP, 'Connects WordPress to AI agents through MCP.'),
    ('WordPress/php-toolkit', 'PHP Toolkit', WP, 'PHP components without dependencies.'),
    ('WordPress/contributor-toolkit', 'Contributor Toolkit', WP, 'Desktop tools for WordPress contributors.'),
    ('WordPress/wordpress-playground', 'WordPress Playground', WP, 'Runs WordPress in the browser.'),
    ('WordPress/twentytwentyfive', 'Twenty Twenty-Five', WP, 'The default block theme released with WordPress 6.7.'),
    ('WordPress/WPCredits', 'WPCredits', WP, 'A WordPress Foundation program for university students.'),
    ('WordPress/test-handbook', 'Test Team Handbook', WP, 'The handbook of the WordPress Test Team.'),
    ('WordPress/hosting-handbook', 'Hosting Team Handbook', WP, 'The handbook of the WordPress Hosting Team.'),
    ('WordPress/abilities-api', 'Abilities API', WP, 'Lets plugins and themes declare what they can do.'),
    ('wptide/wptide', 'Tide', WP, 'Automated tests for WordPress.org themes and plugins.'),
    ('wptide/docs', 'Tide documentation', WP, 'Documentation for the Tide project.'),
    ('wp-cli/handbook', 'WP-CLI Handbook', WP, 'Documentation for the WordPress command line tool.'),
    ('woocommerce/woocommerce-gateway-stripe', 'WooCommerce Stripe', WOO, 'Stripe payments for WooCommerce stores.'),
    ('woocommerce/woocommerce', 'WooCommerce', WOO, 'The ecommerce platform for WordPress.'),
    ('Automattic/jetpack', 'Jetpack', WOO, 'Security, performance and growth tools for WordPress.'),
    ('Automattic/co-authors-plus', 'Co-Authors Plus', WOO, 'Several authors on one WordPress post.'),
    ('Automattic/wordpress-activitypub', 'ActivityPub', WOO, 'Connects WordPress sites to the fediverse.'),
    ('woocommerce/action-scheduler', 'Action Scheduler', WOO, 'A background job queue for WordPress.'),
    ('Automattic/wp-calypso', 'Calypso', WOO, 'The WordPress.com admin interface.'),
    ('wp-graphql/wp-graphql', 'WPGraphQL', WIDER, 'A GraphQL API for WordPress.'),
    ('GatherPress/gatherpress', 'GatherPress', WIDER, 'Event management for WordPress communities.'),
    ('gocodebox/lifterlms', 'LifterLMS', WIDER, 'Online courses on WordPress.'),
    ('Fueled/ai-provider-for-ollama', 'AI Provider for Ollama', WIDER, 'Connects WordPress AI to local models.'),
    ('10up/distributor', 'Distributor', WIDER, 'Shares content between WordPress sites.'),
    ('wpengine/faustjs', 'Faust.js', WIDER, 'Headless WordPress sites with Next.js.'),
    ('ibericode/mailchimp-for-wordpress', 'Mailchimp for WordPress', WIDER, 'Newsletter sign-ups for WordPress.'),
    ('WPManageNinja/fluent-smtp', 'FluentSMTP', WIDER, 'Email delivery for WordPress.'),
    ('10up/classifai', 'ClassifAI', WIDER, 'AI content tools for WordPress.'),
    ('10up/ElasticPress', 'ElasticPress', WIDER, 'Elasticsearch for WordPress.'),
    ('google/site-kit-wp', 'Site Kit by Google', WIDER, 'Google services in WordPress.'),
    ('humanmade/S3-Uploads', 'S3 Uploads', WIDER, 'Stores WordPress uploads on Amazon S3.'),
    ('xwp/stream', 'Stream', WIDER, 'An activity log for WordPress.'),
    ('Yoast/wordpress-seo', 'Yoast SEO', WIDER, 'Search optimisation for WordPress.'),
    ('strangerstudios/paid-memberships-pro', 'Paid Memberships Pro', WIDER, 'Memberships for WordPress.'),
    ('ultimatemember/ultimatemember', 'Ultimate Member', WIDER, 'User profiles for WordPress.'),
    ('Fueled/.github', 'Fueled developer tools', WIDER, 'Shared workflows for Fueled projects.'),
]

TIMELINE = '''query($endCursor: String) {
  repository(owner: "WordPress", name: "gutenberg") {
    issue(number: %d) {
      timelineItems(first: 50, after: $endCursor, itemTypes: [CROSS_REFERENCED_EVENT]) {
        pageInfo { hasNextPage endCursor }
        nodes { ... on CrossReferencedEvent { source { ... on PullRequest {
          number state author { login } repository { nameWithOwner }
          reviews(first: 60) { nodes { author { login } } }
        } } } }
      }
    }
  }
}''' % TYPESCRIPT_ISSUE


def gh(*args):
    """Run a GitHub CLI command and stop on any error, so a partial result is never saved."""
    result = subprocess.run(['gh', *args], capture_output=True, text=True)
    if result.returncode:
        sys.exit(f'GitHub request failed, nothing was saved.\n{result.stderr.strip()}')
    return result.stdout


def lines(text):
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def project_prs(repo):
    """Own pull requests in a repository. Read from the repository's list, because GitHub search can miss merges."""
    path = f'repos/{repo}/issues?creator={USER}&state=all&per_page=100'
    rows = lines(gh('api', '--paginate', path, '-q', '.[] | select(.pull_request) | '
                    '{number, title, state, created: .created_at, merged: .pull_request.merged_at} | @json'))
    return sorted(rows, key=lambda p: p['merged'] or p['created'], reverse=True)


def row(pr, date):
    title = pr['title'].strip().replace('`', '')
    if CONVENTIONAL.match(title):
        title = CONVENTIONAL.sub('', title)
        title = title[:1].upper() + title[1:]
    return {'ref': f"#{pr['number']}", 'title': title, 'date': pr[date][:10]}


def in_review(prs):
    return [row(p, 'created') for p in prs if p['state'] == 'open']


def search_core_commits():
    """Commits in WordPress trunk that name the user in a props paragraph."""
    found, page = {}, 1
    while True:
        data = json.loads(gh('api', '-X', 'GET', 'search/commits', '-f', f'q=repo:WordPress/wordpress-develop {PROPS_NAME}',
                             '-f', 'per_page=100', '-f', f'page={page}'))
        for item in data['items']:
            message = item['commit']['message']
            revision = re.search(r'/trunk@(\d+) ', message)
            has_props = any(re.search(r'\bprops\b', part, re.I) and re.search(rf'\b{PROPS_NAME}\b', part, re.I)
                            for part in re.split(r'\n\s*\n', message))
            if revision and has_props:
                found[int(revision[1])] = {
                    'ref': f'r{revision[1]}',
                    'title': message.split('\n')[0].strip().rstrip('.').replace('`', ''),
                    'date': item['commit']['committer']['date'][:10],
                }
        if page * 100 >= data['total_count']:
            return [found[key] for key in sorted(found, reverse=True)]
        page += 1


def typescript_project():
    nodes = lines(gh('api', 'graphql', '--paginate', '-f', f'query={TIMELINE}', '-q',
                     '.data.repository.issue.timelineItems.nodes[].source | select(.number) | @json'))
    prs = {n['number']: n for n in nodes if n['repository']['nameWithOwner'] == 'WordPress/gutenberg'}.values()
    login = lambda node: (node['author'] or {}).get('login')
    return {
        'mine': {p['number'] for p in prs if login(p) == USER and p['state'] == 'MERGED'},
        'total': sum(p['state'] == 'MERGED' for p in prs),
        'reviewed': sum(login(p) != USER and any(login(r) == USER for r in p['reviews']['nodes']) for p in prs),
    }


CONVENTIONAL = re.compile(r'^(feat|fix|test|docs|ci|chore|build)(\([^)]*\))?:\s*', re.I)


def kind(title):
    """Sort a change by its title. Anything unclear is a fix or improvement."""
    prefix = CONVENTIONAL.match(title)
    if prefix and prefix[1].lower() in ('feat', 'fix'):
        return 'fixes'
    if re.search(r'^tests?\b|\bunit tests?\b|\btest (coverage|suites?)\b|\bassert\w*\b|\bscript test\b', title, re.I):
        return 'tests'
    if re.search(r'\b(docs?|docblocks?|documentation|document|handbook|readme|spelling|translat\w+|typos?)\b', title, re.I):
        return 'docs'
    if re.search(r'^ci\b|phpstan|phpcs|checkjs|tsconfig|typescript|lint|vendored|coding standards', title, re.I):
        return 'quality'
    return 'fixes'


def main():
    print('Reading from GitHub...')
    reviews = json.loads(gh('api', '-X', 'GET', 'search/issues', '-f',
                            f'q=is:pr reviewed-by:{USER} -author:{USER} {OTHERS_WORK}', '-f', 'per_page=1'))['total_count']
    core = search_core_commits()
    typescript = typescript_project()

    projects, packages = [], {}
    for repo, name, group, description in PROJECTS:
        prs = project_prs(repo)
        done = [p for p in prs if p['merged']]
        if not done:
            continue
        items = []
        for pr in done:
            item = row(pr, 'merged')
            if repo == 'WordPress/gutenberg' and pr['number'] in typescript['mine']:
                item['kind'] = 'typescript'
                package = pr['title'].split(':')[0].strip() if ':' in pr['title'] else 'Other'
                packages[package] = packages.get(package, 0) + 1
            else:
                item['kind'] = kind(pr['title'])
            items.append(item)
        projects.append({
            'slug': repo.split('/')[1].lower(), 'repo': repo, 'name': name, 'group': group, 'description': description,
            'merged': items,
            'open': in_review(prs),
        })

    data = {
        'checked_on': datetime.date.today().isoformat(),
        'reviews': reviews,
        'core': {
            'commits': core,
            'open': in_review(project_prs('WordPress/wordpress-develop')),
        },
        'typescript': {
            'mine': len(typescript['mine']), 'total': typescript['total'], 'reviewed': typescript['reviewed'],
            'packages': dict(sorted(packages.items(), key=lambda p: -p[1])),
        },
        'projects': projects,
    }
    if sum(packages.values()) != len(typescript['mine']):
        sys.exit('The TypeScript counts do not match, nothing was saved.')

    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, 'w', encoding='utf-8') as file:
        json.dump(data, file, ensure_ascii=False, indent=1)
        file.write('\n')

    print(f"Core commits with props: {len(core)}")
    print(f"Merged pull requests: {sum(len(p['merged']) for p in projects)} across {len(projects)} projects")
    print(f"Reviews for others: {reviews}")
    print(f"TypeScript project: {len(typescript['mine'])} of {typescript['total']}, {typescript['reviewed']} reviewed")


if __name__ == '__main__':
    main()
