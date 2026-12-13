"""Run against a local Vite server with Google Chrome and Python Playwright installed.

    python tests/responsive_device.py http://localhost:5173

The trip, weather and basemap responses are local fixtures.
"""

import sys
from datetime import datetime, timedelta
from time import sleep
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def plan(trip):
    origin, destination = ([trip[key]['lon'], trip[key]['lat']] for key in ('origin', 'destination'))
    routes = []
    for rank, letter in enumerate('abc', 1):
        mid = [(origin[0] + destination[0]) / 2, (origin[1] + destination[1]) / 2 + rank - 2]
        routes.append(dict(
            id=letter, name=f'Route {letter.upper()}', rank=rank, recommended=rank == 1, source='mapbox',
            distance_mi=1000, duration_s=56000, arrival=(datetime.fromisoformat(trip['departure']) + timedelta(seconds=56000)).isoformat(),
            geometry=dict(type='LineString', coordinates=[origin, mid, destination]), timeline=[0, 28000, 56000],
            checkpoints=[], summary=dict(avg_risk=0, has_no_travel=False, miles_by_level=dict(
                low=1000, moderate=0, high=0, severe=0, no_travel=0, unknown=0)),
        ))
    return dict(routes=routes, warnings=[], recommendation=dict(route_id='a', reason='Lowest average risk.'))


def fixture(route):
    url = urlsplit(route.request.url)
    if url.path.startswith('/api/'):
        headers = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': 'Content-Type',
                   'Access-Control-Allow-Methods': 'GET, POST, OPTIONS'}
        if route.request.method == 'OPTIONS':
            return route.fulfill(status=204, headers=headers)
        data = {'ok': True}
        if url.path.endswith('/plan'):
            data = plan(route.request.post_data_json)
        if url.path.endswith('/heatmap'):
            start = datetime.fromisoformat(route.request.post_data_json['departure']).replace(minute=0, second=0, microsecond=0)
            data = dict(hours=[(start + timedelta(hours=i)).isoformat() for i in range(49)], points=[[-96, 40]],
                        **{layer: [[0] * 49] for layer in ('risk', 'wind', 'rain', 'snow')})
        return route.fulfill(json=data, headers=headers)
    if url.hostname in ('127.0.0.1', 'localhost', '::1'):
        return route.continue_()
    if '/styles/v1/' in url.path:
        return route.fulfill(json={'version': 8, 'sources': {}, 'layers': [{'id': 'base', 'type': 'background'}]})
    route.fulfill(json={})


def swipe(cdp, x, y, dx, dy, steps):
    def event(kind, points):
        cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': points})
    event('touchStart', [{'x': x, 'y': y}])
    for i in range(1, steps + 1):
        event('touchMove', [{'x': x + dx * i / steps, 'y': y + dy * i / steps}])
        sleep(.003)
    event('touchEnd', [])


def check_device(browser, url, width, height):
    mobile = width == 390
    page = browser.new_page(viewport=dict(width=width, height=height), has_touch=True, is_mobile=True, device_scale_factor=2)
    page.set_default_timeout(6000)
    cdp = page.context.new_cdp_session(page)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.route('**/*', fixture)
    page.goto(url)
    sheet = page.locator('[data-vaul-drawer]')
    cards = page.locator('.route-card')

    def at(top):
        page.wait_for_function('top => Math.abs(document.querySelector("[data-vaul-drawer]").getBoundingClientRect().top - top) < 1', arg=top)
        sheet.evaluate('e => Promise.all(e.getAnimations().map(a => a.finished))')

    def flick(dy):
        grip = sheet.get_by_role('button', name='Resize trip planner').bounding_box()
        swipe(cdp, width / 2, grip['y'] + grip['height'] / 2, 0, dy, 2)

    def check_targets():
        # The visual label is the target for visually hidden radio inputs.
        small = page.locator('button,summary,[role=button],[role=slider],input:not([type=radio]),.spacing-choice,a').evaluate_all("""
          elements => elements.filter(e => e.checkVisibility()).filter(e => {
            const r = e.getBoundingClientRect(); return r.width < 44 || r.height < 44
          }).map(e => e.outerHTML.slice(0, 120))
        """)
        assert not small, small

    if mobile:
        at(68)
    else:
        expect(sheet).to_have_count(0)
        assert page.locator('.sidebar').bounding_box()['width'] == 320
        assert page.locator('.map-overview').bounding_box()['width'] == 704
    check_targets()
    page.get_by_role('button', name='Use sample trip').tap()
    page.get_by_role('button', name='Plan routes').tap()
    expect(cards).to_have_count(3)
    if mobile:
        at(400)
        first = cards.first.bounding_box()
        carousel = page.get_by_role('list', name='Route options')
        assert first['width'] == 304 and carousel.evaluate("e => getComputedStyle(e).scrollSnapType") == 'x mandatory'
        swipe(cdp, width - 60, first['y'] + 40, -255, 0, 9)
        page.wait_for_function("document.querySelector('.route-list').scrollLeft > 200")
        cards.nth(1).tap()
        expect(cards.nth(1)).to_have_attribute('aria-pressed', 'true')
        flick(-165)
        at(68)
        a, b = cards.first.bounding_box(), cards.nth(1).bounding_box()
        assert b['y'] >= a['y'] + a['height'] and b['x'] == a['x']
        flick(330)
        at(694)
        bar = page.locator('.forecast-controls').bounding_box()
        assert abs(694 - bar['y'] - bar['height'] - 12) < 1
        # Deliver the next tap after Chrome's synthetic fling has stopped.
        page.wait_for_timeout(2000)
        page.locator('.layer-picker summary').tap()
        page.get_by_role('button', name='Wind', exact=True).tap()
        expect(page.locator('.risk-legend h2')).to_have_text('Wind')
        sheet.get_by_role('button', name='Resize trip planner').tap()
        at(400)
        page.get_by_role('button', name='Edit', exact=True).tap()
        at(68)
        page.locator('#load').fill('32123')
        for boundary, count in [(641, 0), (640, 1)]:
            page.set_viewport_size(dict(width=boundary, height=height))
            expect(sheet).to_have_count(count)
            expect(page.locator('#load')).to_have_value('32123')
    else:
        cards.nth(1).tap()
        expect(cards.nth(1)).to_have_attribute('aria-pressed', 'true')
    check_targets()
    assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
    assert not errors, errors
    page.close()
    print(f'{width}x{height} passed')


if __name__ == '__main__':
    with sync_playwright() as playwright:
        chrome = playwright.chromium.launch(channel='chrome')
        for size in [(390, 844), (1024, 768)]:
            check_device(chrome, sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:5173', *size)
        chrome.close()
