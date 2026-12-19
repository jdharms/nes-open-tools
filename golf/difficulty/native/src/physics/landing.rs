use super::*;

pub(super) fn contact(b: &mut Ball, shot: &Shot, t: &Tables, hi_lo: u8) {
    let first = b.bounce_state == 0;
    if first {
        first_contact(b, shot, t);
    }
    b.curve = 0;
    b.landing_processed = 1;
    bounce(b);

    match b.lie {
        GREEN => green(b, first, hi_lo),
        0 | 1 => fairway(b, first, hi_lo, shot.spin),
        ROUGH => {
            let k = if first {
                b.penalty.checked_add(0x40).unwrap_or(0xf0)
            } else {
                b.rough_depth * 4 + 0x0f
            };
            roll(b, 4, k, hi_lo, 5);
        }
        BUNKER => bunker(b, first, t, hi_lo),
        WATER => water(b, hi_lo),
        _ => roll(b, 6, if first { 0x70 } else { 0x14 }, hi_lo, 8),
    }
}

fn first_contact(b: &mut Ball, shot: &Shot, t: &Tables) {
    if b.lie < ROUGH || (b.lie == ROUGH && b.rough_depth == 0) {
        let row = if b.lie == ROUGH { 3 } else { 0 };
        let strength = high_product(t.landing_kick[row + b.launch_depth as usize], b.rng as u8);
        let speed = middle(b.vy);
        let speed = if negative(b.vy) {
            speed.wrapping_neg()
        } else {
            speed
        };
        let amount = strength as u32 * speed as u32;
        b.vx = add(b.vx, amount, b.rng >= 0x8000);
    }
    if shot.club >= 4 && shot.spin >= BACK_1 && b.lie == GREEN && b.launch_lie != ROUGH {
        let bite = |v: u8| {
            if shot.spin == BACK_1 {
                (v << 1).wrapping_add(v).wrapping_add(v >> 7) >> 1
            } else {
                v << 1
            }
        };
        b.spin_x = bite(b.spin_x);
        b.spin_y = bite(b.spin_y);
    }
}

fn bounce(b: &mut Ball) {
    b.vz = b.vz.wrapping_neg();
    if b.vz >= 0x8000_0000 {
        return;
    }
    let half = (b.vz & MASK24) >> 1;
    let low = half - (half >> 2);
    b.vz = (b.vz & !MASK24) | if low >= 0x10000 { low } else { 0 };
}

fn green(b: &mut Ball, first: bool, hi_lo: u8) {
    slope_axis(&mut b.vx, &mut b.vy, b.slope_x, b.slope_y, b.green_flags);
    slope_axis(&mut b.vy, &mut b.vx, b.slope_y, b.slope_x, b.green_flags);
    let mut k = if hi_lo >= 0x80 {
        1u8
    } else if first {
        b.penalty.wrapping_add(0x20)
    } else if hi_lo == 0 {
        2
    } else {
        3
    };
    if b.green_flags >= 0x80 {
        k = k.wrapping_add(7);
    }
    roll(b, 1, k, hi_lo, 1);
}

fn slope_axis(own: &mut u32, cross: &mut u32, own_slope: u32, cross_slope: u32, flags: u8) {
    let speed = middle(*own);
    let speed = if negative(*own) {
        speed.wrapping_neg()
    } else {
        speed
    };
    let factor = (speed << 1).min(0x40) << 1;
    let direct = high_product(factor, middle(own_slope)) >> 1;
    *own = add(*own, direct as u32, negative(own_slope));
    let product = factor as u16 * middle(cross_slope) as u16;
    let high = (product >> 8) as u8;
    // LD_B6DD keeps only the low byte and uses an arithmetic right shift.
    let cross_term = if flags & 0x40 != 0 {
        (product >> 7) as u8
    } else {
        (high << 1).wrapping_add(high >> 1 | high & 0x80)
    };
    *cross = add(*cross, cross_term as u32, negative(cross_slope));
    *own = add(*own, cross_term as u32, !negative(*own));
}

fn fairway(b: &mut Ball, first: bool, hi_lo: u8, spin: u8) {
    let low = hi_lo >= 0x80;
    let k = if first {
        let coin = (b.rng & 1) as u8;
        let grab = if coin != 0 { 0x30 } else { 0x50 };
        if low {
            grab + 0x10 + coin
        } else if spin >= BACK_1 {
            b.penalty
        } else if hi_lo != 0 {
            grab + 0x40 + coin
        } else {
            grab
        }
    } else if low {
        4
    } else if hi_lo == 0 {
        6
    } else {
        7
    };
    roll(b, 2, k, hi_lo, 2);
}

fn bunker(b: &mut Ball, first: bool, t: &Tables, hi_lo: u8) {
    let impact = (b.vz >> 16) as u8;
    let severity = if impact < 0x0c {
        0
    } else if impact < 0x19 {
        1
    } else {
        2
    };
    let draw = b.rng as u8;
    b.vz = 0;
    b.spin_x = 0;
    b.spin_y = 0;
    b.bunker_depth = if draw < t.bunker_plug_first[severity] {
        0
    } else if draw < t.bunker_plug_second[severity] {
        1
    } else {
        2
    };
    if severity != 0 {
        b.view = OVERHEAD;
        b.stop();
    } else {
        friction(b, if first { 0x60 } else { 0x14 }, hi_lo);
        finish(b, 6);
    }
}

fn water(b: &mut Ball, hi_lo: u8) {
    let state = b.water_skip_state;
    if state == 0 {
        b.stop();
        return;
    }
    if state >= 0x80 {
        if (b.vz >> 16) as u8 >= 0x30 || random(&mut b.rng) < 0xe6 {
            b.stop();
            return;
        }
        b.water_skip_state = 1;
    }
    b.water_skip_state -= 1;
    b.vz = (b.vz & MASK24) >> 1 | (b.vz & !MASK24);
    roll(b, 3, 3, hi_lo, 4);
}

fn roll(b: &mut Ball, window: u8, k: u8, hi_lo: u8, spend: u8) {
    friction(b, k, hi_lo);
    let brake = |v: u32, spin: u8, positive: bool| {
        let amount = (spin >> 1).wrapping_add(spin).wrapping_add(spin & 1);
        add(v, amount as u32, !positive)
    };
    b.vx = brake(b.vx, b.spin_x, b.spin_x_positive);
    b.vy = brake(b.vy, b.spin_y, b.spin_y_positive);
    b.spin_x = b.spin_x.wrapping_sub(spend);
    b.spin_y = b.spin_y.wrapping_sub(spend);
    finish(b, window);
}

fn friction(b: &mut Ball, mut k: u8, hi_lo: u8) {
    if k >= 0x40 && hi_lo >= 0x80 {
        k = k.wrapping_sub((hi_lo.wrapping_neg() << 4).min(0x3f));
    }
    let slow = |v: u32| {
        let negative = negative(v);
        let size = if negative { v.wrapping_neg() } else { v } & 0xffff;
        let amount = (size * k as u32) >> 8;
        add(v, amount, !negative)
    };
    b.vx = slow(b.vx);
    b.vy = slow(b.vy);
}

fn finish(b: &mut Ball, window: u8) {
    b.bounce_state = 1;
    if b.spin_x >= 0xf0 {
        b.spin_x = 0;
    }
    if b.spin_y >= 0xf0 {
        b.spin_y = 0;
    }
    if b.spin_x == 0
        && b.spin_y == 0
        && middle(b.vx).wrapping_add(window) < window * 2
        && middle(b.vy).wrapping_add(window) < window * 2
    {
        b.stop();
    }
}
