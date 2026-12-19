use super::*;

const OUT_OF_REACH: u8 = 0xf0;

pub(super) struct Cup {
    pub(super) x: u16,
    pub(super) y: u16,
    pub(super) aim: u8,
    pub(super) putting: bool,
}

impl Cup {
    pub(super) fn update_view(&self, b: &mut Ball, t: &Tables) {
        self.update(b, t);
        if b.cup_y != OUT_OF_REACH {
            if b.view != CUP_VIEW {
                b.view = CUP_VIEW;
                b.cup_entry_y = 0xff;
            }
        } else if b.view == CUP_VIEW {
            if b.cup_slow_motion < 0x80 {
                self.halve_speed(b);
            }
            b.cup_slow_motion = 0;
            if b.height < 0x8000_0000 {
                b.height >>= 1;
            }
            b.view = GREEN_VIEW;
        }
    }

    fn update(&self, b: &mut Ball, t: &Tables) {
        let Some(lift) = self.place(b, t) else {
            b.cup_y = OUT_OF_REACH;
            return;
        };
        if b.cup_slow_motion >= 0x80 {
            let gravity = if b.cup_drop != 0 { 0x02 } else { 0x4e };
            b.cup_bob_speed = b.cup_bob_speed.wrapping_add(gravity);
            b.cup_bob = b.cup_bob.wrapping_add(b.cup_bob_speed);
            if b.cup_bob < 0x8000 {
                b.cup_slow_motion = b.cup_slow_motion.wrapping_add(1);
                b.cup_bob &= 0xff;
            }
            return;
        }
        b.cup_bob &= 0xff;
        self.over_cup(b, t, lift);
        if !self.putting
            && b.flagstick == 0
            && (0x6f..0x92).contains(&b.cup_x)
            && (0xaf..0xba).contains(&b.cup_y)
        {
            b.flagstick = 0xff;
        }
    }

    fn place(&self, b: &mut Ball, t: &Tables) -> Option<u16> {
        let dx = ((b.x >> 8) as u16).wrapping_sub(self.x) << 3;
        let dy = self.y.wrapping_sub((b.y >> 8) as u16) << 3;
        let (across, along) = rotate(dx, dy, self.aim.wrapping_add(0x80), t);
        if (middle(across) as i8).unsigned_abs() >= if b.view == CUP_VIEW { 6 } else { 5 } {
            return None;
        }
        b.cup_x = middle(across * 20).wrapping_add(0x80);
        let along = (middle(along).wrapping_add(4) as u16 * 256) | (along & 0xff) as u16;
        if along >= 0x1400 {
            return None;
        }
        let y = (along.wrapping_mul(6) >> 8) as u8;
        let row = 0xc6u8.wrapping_sub(y);
        if row < 0x54 || (b.view != CUP_VIEW && row >= 0xc4) {
            return None;
        }
        b.cup_y = row;
        let height = (b.height >> 16) as u16;
        let lift = height >> 2;
        if height >= 0x200 || (b.bounce_state == 0 && lift >= 0x20) {
            None
        } else {
            Some(lift)
        }
    }

    fn over_cup(&self, b: &mut Ball, t: &Tables, lift: u16) {
        if lift != 0 {
            b.cup_frames = 0;
            return;
        }
        if column(b.cup_x).is_some_and(|i| (t.cup_top[i]..t.cup_bottom[i]).contains(&b.cup_y)) {
            b.cup_last_x = b.cup_x;
            if b.cup_entry_y == 0xff {
                b.cup_entry_y = b.cup_y;
            }
            b.cup_frames = b.cup_frames.wrapping_add(1);
            if speed(b) < 0x1c && b.cup_frames >= 2 {
                hole_out(b);
            }
        } else if b.cup_frames != 0 {
            if b.landing_processed == 0 || (speed(b) >= 0x18 && b.flagstick != 0) || b.cup_y < 0xb5
            {
                b.cup_frames = 0;
            } else if speed(b) >= 0x28 {
                self.lip_out(b);
            } else {
                b.cup_x = b.cup_last_x;
                b.cup_y = t.cup_bottom[column(b.cup_x).unwrap_or(0)];
                if !(0x6a..0x95).contains(&b.cup_x) {
                    let drop = speed(b).wrapping_sub(0x10);
                    b.cup_drop = if drop & 0x80 != 0 { 8 } else { drop.max(8) };
                } else if b.cup_entry_y < 0xb5 {
                    b.cup_slow_motion = b.cup_slow_motion.wrapping_add(1);
                    if b.cup_slow_motion == 0 {
                        self.lip_out(b);
                        return;
                    }
                }
                hole_out(b);
            }
        }
    }

    fn lip_out(&self, b: &mut Ball) {
        if (0x60..0xa0).contains(&b.cup_x) {
            b.cup_bob_speed = (speed(b).min(0x50) as u16 * 0x12).wrapping_neg();
            b.cup_slow_motion = 0xff;
            b.cup_bob = 0xffff;
            self.halve_speed(b);
        }
        b.cup_frames = 0;
    }

    fn halve_speed(&self, b: &mut Ball) {
        b.vx = halve(b.vx);
        b.vy = halve(b.vy);
        if self.putting {
            b.vx = halve(b.vx);
            b.vy = halve(b.vy);
        }
    }
}

fn column(x: u8) -> Option<usize> {
    let index = x.wrapping_sub(0x58);
    (index < 0x50).then(|| index.min(0x4f - index) as usize)
}

fn speed(b: &Ball) -> u8 {
    let size = |v| {
        if negative(v) {
            middle(v).wrapping_neg()
        } else {
            middle(v)
        }
    };
    size(b.vx).saturating_add(size(b.vy))
}

fn hole_out(b: &mut Ball) {
    b.stopped = true;
    b.holed = true;
}
