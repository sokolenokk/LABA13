"""Тесты AuctionBroker."""
from __future__ import annotations

import asyncio

import pytest

from app.auction import AuctionBroker, Offer, pick_winner


@pytest.mark.asyncio
async def test_deposit_into_open_slot():
    b = AuctionBroker()
    await b.open("o-1")
    assert await b.deposit(Offer("a-1", "o-1", 5.0)) is True
    assert await b.deposit(Offer("a-2", "o-1", 3.0)) is True
    closed = await b.close("o-1")
    assert {o.agent_id for o in closed} == {"a-1", "a-2"}


@pytest.mark.asyncio
async def test_deposit_into_closed_slot_returns_false():
    b = AuctionBroker()
    assert await b.deposit(Offer("a-1", "o-x", 5.0)) is False


@pytest.mark.asyncio
async def test_wait_collects_offers_within_window():
    b = AuctionBroker()
    await b.open("o-1")

    async def feed():
        await asyncio.sleep(0.01)
        await b.deposit(Offer("a-1", "o-1", 5.0))
        await asyncio.sleep(0.01)
        await b.deposit(Offer("a-2", "o-1", 3.0))

    feeder = asyncio.create_task(feed())
    offers = await b.wait("o-1", window=0.05)
    await feeder
    assert len(offers) == 2


@pytest.mark.asyncio
async def test_wait_returns_empty_if_no_offers():
    b = AuctionBroker()
    await b.open("o-1")
    offers = await b.wait("o-1", window=0.02)
    assert offers == []


def test_pick_winner_min_cost():
    winner = pick_winner([
        Offer("a-1", "o-1", 5.0),
        Offer("a-2", "o-1", 3.0),
        Offer("a-3", "o-1", 4.0),
    ])
    assert winner.agent_id == "a-2"


def test_pick_winner_none_on_empty():
    assert pick_winner([]) is None


def test_pick_winner_breaks_tie_by_agent_id():
    winner = pick_winner([
        Offer("zeta", "o-1", 3.0),
        Offer("alpha", "o-1", 3.0),
    ])
    assert winner.agent_id == "alpha"
