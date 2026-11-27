import pytest
import random

def test_random_location(client, mocker):
    loc1 = {
        'lat': 100.0,
        'lng': 200.0,
        'heading': 90.0
    }
    loc2 = loc1.copy()
    loc2['lat'] = 250
    mocker.patch.object(random, 'choice', return_value=loc2)
    mocker.patch('app.locations.EUROPE_LOCATIONS', [loc1, loc2])
    resp = client.get('/single-player/random_location/')

    assert resp.status_code == 200
    assert resp.json() == loc2

def test_submit_location_no_loc(client):
    resp = client.post('/single-player/submit_location/', json={
        'heading': 17
    })

    assert resp.status_code == 422

def test_submit_location(client, mocker, create_session_cookie):
    loc1 = {
        'lat': 16.5,
        'lng': 15.6
    }
    guess = {
        'lat': 17.5,
        'lng': 22.6
    }
    mocker.patch('app.routes.single_player.calculate_line_distance', return_value=15)
    mocker.patch('app.routes.single_player.calculate_score', return_value=122)
    
    resp = client.post('/single-player/submit_location/', json=guess, cookies={
        'session': create_session_cookie({'location': loc1})
    })

    assert resp.status_code == 200
    assert resp.json()['distance'] == 15
    assert resp.json()['score'] == 122
    assert resp.json()['guess'] == guess
    assert resp.json()['target'] == loc1