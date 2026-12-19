//! The solver's shot-to-rest physics, following the matching Python routines.
//! Positions and velocities retain the game's fixed-point register widths.
mod cup;
mod landing;
mod scene;

const MASK24: u32 = 0x00ff_ffff;
const ROUGH: u8 = 2;
const BUNKER: u8 = 3;
const WATER: u8 = 4;
const OUT: u8 = 5;
const GREEN: u8 = 6;
const PUTTER: u8 = 15;
const BACK_1: u8 = 3;
const OVERHEAD: u8 = 0;
const GREEN_VIEW: u8 = 0x40;
const BEHIND: u8 = 0x80;
const CUP_VIEW: u8 = 0xc0;

#[repr(C)]
pub struct Tables {
    trig: [u8; 256],
    club_loft: [u8; 16],
    penalty_to_first_bounce: [u8; 12],
    club_distance: [u8; 15],
    putter_distance: [u8; 3],
    putter_distance_off_green: [u8; 3],
    rough_penalty_wood: [u8; 2],
    rough_penalty_iron: [u8; 2],
    rough_variance: [u8; 2],
    swing_speed_power: [u8; 3],
    bunker_penalty_wood: [u8; 3],
    bunker_penalty_iron: [u8; 3],
    bunker_variance: [u8; 4],
    club_forgiveness: [u8; 16],
    timing_power: [u8; 0x39],
    club_hi_lo: [u8; 16],
    landing_kick: [u8; 6],
    bunker_plug_first: [u8; 3],
    bunker_plug_second: [u8; 3],
    cup_top: [u8; 40],
    cup_bottom: [u8; 40],
}

#[repr(C)]
pub struct Shot {
    x: u32,
    y: u32,
    frames_to_impact: u16,
    rng: u16,
    club: u8,
    speed: u8,
    power: u8,
    accuracy: u8,
    hi_lo: i8,
    spin: u8,
    aim: u8,
    bunker_depth: u8,
}

#[repr(C)]
pub struct SceneInput {
    memory: *const scene::Memory,
    aim: u8,
}

#[repr(C)]
pub struct Rest {
    x: u32,
    y: u32,
    drop_x: u32,
    drop_y: u32,
    lie: u8,
    bunker_depth: u8,
    holed: u8,
    stopped: u8,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct Terrain {
    slope_x: u32,
    slope_y: u32,
    lie: u8,
    rough_depth: u8,
    green_flags: u8,
    attributes: u8,
}

const OFF_COURSE: Terrain = Terrain {
    slope_x: 0,
    slope_y: 0,
    lie: OUT,
    rough_depth: 0,
    green_flags: 0,
    attributes: 0,
};

struct Ground<'a> {
    pixels: &'a [Terrain],
    uniform: Option<&'a Terrain>,
}

impl Ground<'_> {
    fn at(&self, x: u8, y: u16) -> Terrain {
        if let Some(terrain) = self.uniform {
            return *terrain;
        }
        if x >= 176 {
            return OFF_COURSE;
        }
        self.pixels
            .get(y as usize * 176 + x as usize)
            .copied()
            .unwrap_or(OFF_COURSE)
    }
}

#[derive(Default)]
struct Ball {
    x: u32,
    y: u32,
    height: u32,
    vx: u32,
    vy: u32,
    vz: u32,
    spin_x: u8,
    spin_y: u8,
    spin_x_positive: bool,
    spin_y_positive: bool,
    curve: u8,
    curve_direction: bool,
    slope_x: u32,
    slope_y: u32,
    penalty: u8,
    lie: u8,
    rough_depth: u8,
    bunker_depth: u8,
    green_flags: u8,
    launch_lie: u8,
    launch_depth: u8,
    bounce_state: u8,
    water_skip_state: u8,
    rng: u16,
    view: u8,
    tree_hit: u8,
    tree_hit_seen: bool,
    landing_processed: u8,
    scene_depth: u8,
    readout_position: Option<(u8, u16)>,
    screen_x: u8,
    in_green_box: bool,
    previous_lie: u8,
    bunker_frames: u8,
    bunker_exit_armed: bool,
    bunker_x: u32,
    bunker_y: u32,
    drop_x: u32,
    drop_y: u32,
    frame_counter: u8,
    screen_y: u16,
    cup_x: u8,
    cup_y: u8,
    cup_bob: u16,
    cup_bob_speed: u16,
    cup_last_x: u8,
    cup_entry_y: u8,
    cup_frames: u8,
    cup_slow_motion: u8,
    cup_drop: u8,
    flagstick: u8,
    holed: bool,
    stopped: bool,
}

impl Ball {
    fn pixel_x(&self) -> u8 {
        (self.x >> 16) as u8
    }

    fn pixel_y(&self) -> u16 {
        (self.y >> 16) as u16
    }

    fn observe(&mut self, t: Terrain) {
        self.lie = t.lie;
        self.in_green_box = t.attributes & 1 != 0;
        if t.lie == ROUGH {
            self.rough_depth = t.rough_depth;
        }
        if self.in_green_box || t.lie == GREEN {
            self.green_flags = t.green_flags;
        }
        if t.lie == GREEN {
            self.slope_x = t.slope_x;
            self.slope_y = t.slope_y;
        }
    }

    fn save_drop(&mut self) {
        if self.lie != WATER && self.lie != OUT {
            self.drop_x = self.x;
            self.drop_y = self.y;
        }
    }

    fn stop(&mut self) {
        self.bounce_state = 2;
        self.stopped = true;
        self.vx = 0;
        self.vy = 0;
    }
}

#[inline]
fn negative(v: u32) -> bool {
    v & 0x800000 != 0
}

#[inline]
fn middle(v: u32) -> u8 {
    (v >> 8) as u8
}

#[inline]
fn high_product(a: u8, b: u8) -> u8 {
    ((a as u16 * b as u16) >> 8) as u8
}

#[inline]
fn halve(v: u32) -> u32 {
    v >> 1 | v & 0x800000
}

#[inline]
fn add(v: u32, amount: u32, subtract: bool) -> u32 {
    (if subtract {
        v.wrapping_sub(amount)
    } else {
        v.wrapping_add(amount)
    }) & MASK24
}

fn random(state: &mut u16) -> u8 {
    let mut a = 0x35u8;
    for _ in 0..11 {
        let carry = (*state >> 15) as u8;
        *state <<= 1;
        a = (a << 2) | carry << 1 | a >> 7;
        a ^= *state as u8;
        a <<= 1;
        a ^= *state as u8;
        a = (a >> 2 ^ 0xff) & 1;
        *state |= a as u16;
    }
    *state as u8
}

fn launch(shot: &Shot, terrain: Terrain, t: &Tables, hi_lo: u8) -> Ball {
    let club = shot.club as usize;
    let speed = shot.speed as usize;
    let mut b = Ball {
        x: shot.x,
        y: shot.y,
        rng: shot.rng,
        bunker_depth: shot.bunker_depth,
        launch_lie: terrain.lie,
        previous_lie: terrain.lie,
        frame_counter: 1,
        bunker_x: shot.x,
        bunker_y: shot.y,
        view: if terrain.lie == GREEN {
            GREEN_VIEW
        } else {
            BEHIND
        },
        water_skip_state: 0xff,
        ..Ball::default()
    };
    b.observe(terrain);
    b.save_drop();

    let putter = shot.club == PUTTER;
    let accuracy = if putter { 0x30 } else { shot.accuracy };
    b.curve_direction = accuracy < 0x30;
    b.curve = accuracy
        .abs_diff(0x30)
        .min(0x18)
        .saturating_sub(t.club_forgiveness[club])
        * 8;

    let perfect = terrain.lie < ROUGH && shot.club == 0 && shot.power == 0 && accuracy == 0x30;
    let mut power = t.timing_power[0x38 - shot.power as usize];
    if !perfect {
        power = power.wrapping_sub(4);
    }
    let mut penalty = if shot.power >= 0x0a { 6 } else { 0 };
    if shot.spin >= BACK_1 {
        penalty += 3;
    }
    let mut aim = shot.aim;
    let multiplier = if !putter {
        t.club_distance[club]
    } else if terrain.lie == GREEN {
        t.putter_distance[speed]
    } else {
        let wobble = random(&mut b.rng) & 0x1f;
        aim = aim
            .wrapping_add(wobble.wrapping_sub(0xf))
            .wrapping_add(u8::from(wobble >= 0xf));
        t.putter_distance_off_green[speed]
    };
    power = high_product(power, multiplier);

    let wood = shot.club < 4;
    if terrain.lie == ROUGH {
        let depth = terrain.rough_depth as usize;
        penalty += depth >> 1;
        b.launch_depth = terrain.rough_depth + 1;
        let scale = if wood {
            t.rough_penalty_wood[depth]
        } else {
            t.rough_penalty_iron[depth]
        };
        power = vary_power(&mut b.rng, power, scale, t.rough_variance[depth]);
    } else if terrain.lie == BUNKER {
        let depth = shot.bunker_depth as usize;
        penalty += 2;
        b.launch_depth = shot.bunker_depth;
        let scale = if wood {
            t.bunker_penalty_wood[depth]
        } else {
            t.bunker_penalty_iron[depth]
        };
        power = vary_power(
            &mut b.rng,
            power,
            scale,
            t.bunker_variance[depth + usize::from(wood)],
        );
        b.bunker_frames = 3;
        b.bunker_exit_armed = true;
    }
    b.penalty = t.penalty_to_first_bounce[penalty];
    power = high_product(t.swing_speed_power[speed], power);
    let loft = t.club_loft[club].wrapping_add(hi_lo);
    b.vz = (t.trig[loft as usize] as u32 * power as u32) << 8;
    let ground_speed = t.trig[loft.wrapping_add(0x40) as usize] as u32 * power as u32;
    let component = |angle: u8| {
        let velocity = (t.trig[(angle & 0x7f) as usize] as u32 * ground_speed) >> 8;
        add(0, velocity, angle >= 0x80)
    };
    b.vx = component(aim);
    b.vy = component(aim.wrapping_sub(0x40));
    let spin_scale = high_product(t.trig[t.club_loft[club] as usize], 0xd0);
    let spin = high_product(spin_scale, power);
    let reverse = aim ^ 0x80;
    let reverse_y = reverse.wrapping_sub(0x40);
    b.spin_x = high_product(t.trig[(reverse & 0x7f) as usize], spin);
    b.spin_y = high_product(t.trig[(reverse_y & 0x7f) as usize], spin);
    b.spin_x_positive = reverse < 0x80;
    b.spin_y_positive = reverse_y < 0x80;
    if putter {
        b.bounce_state = 9;
        b.landing_processed = 9;
    }
    b
}

fn vary_power(rng: &mut u16, power: u8, scale: u8, variance: u8) -> u8 {
    let base = high_product(scale, power);
    let delta = high_product(high_product(random(rng), variance), base);
    if *rng & 0x8000 != 0 {
        base.wrapping_sub(delta)
    } else {
        base.wrapping_add(delta)
    }
}

fn air_frame(b: &mut Ball) {
    // In calm conditions ApplyWindEffect still clears the slope registers and
    // applies lift and curve.
    b.slope_x = 0;
    b.slope_y = 0;
    for (v, spin, positive) in [
        (b.vx, b.spin_x, b.spin_x_positive),
        (b.vy, b.spin_y, b.spin_y_positive),
    ] {
        let moving_positive = !negative(v);
        let speed = if moving_positive {
            middle(v)
        } else {
            middle(v).wrapping_neg()
        };
        let amount = (speed as u32 * spin as u32 * 8) & 0xffff;
        b.vz = if moving_positive ^ positive {
            b.vz.wrapping_add(amount)
        } else {
            b.vz.wrapping_sub(amount + 1)
        };
    }
    if b.curve != 0 {
        let descending = b.vz & 0x0080_0000 != 0;
        let curve_x = middle(if negative(b.vx) {
            b.vx.wrapping_neg()
        } else {
            b.vx
        }) as u32
            * b.curve as u32;
        let curve_y = middle(if negative(b.vy) {
            b.vy.wrapping_neg()
        } else {
            b.vy
        }) as u32
            * b.curve as u32;
        let push_y = if descending {
            curve_x >> 7 & 0xff
        } else {
            curve_x >> 8
        };
        let push_x = if descending {
            (curve_y >> 6 & 0x100) | ((curve_y >> 7) << 1 & 0xff)
        } else {
            curve_y >> 8
        };
        let y_negative = negative(b.vy);
        b.vy = add(b.vy, push_y, !(b.curve_direction ^ negative(b.vx)));
        b.vx = add(b.vx, push_x, b.curve_direction ^ y_negative);
    }
}

/// LE640, the game's rotation of two signed 16-bit inputs.
fn rotate(dx: u16, dy: u16, angle: u8, t: &Tables) -> (u32, u32) {
    let q_cos = angle.wrapping_add(0x40);
    let product = |value: u16, phase: u8| {
        let magnitude =
            ((value as i16).unsigned_abs() as i32 * t.trig[(phase & 0x7f) as usize] as i32) >> 8;
        if (value >= 0x8000) ^ (phase >= 0x80) {
            -magnitude
        } else {
            magnitude
        }
    };
    let u = product(dx, q_cos) - product(dy, angle);
    let v = product(dx, angle) + product(dy, q_cos);
    (u as u32 & MASK24, v as u32 & MASK24)
}

fn divide(numerator: u16, divisor: u16) -> u16 {
    if divisor != 0 && divisor < 0x4000 {
        return numerator / divisor;
    }
    let mut quotient = numerator;
    let mut remainder = 0u16;
    for _ in 0..16 {
        remainder = (remainder << 1) | (quotient >> 15);
        quotient <<= 1;
        let trial = remainder.wrapping_sub(divisor);
        if trial < 0x8000 {
            quotient |= 1;
            remainder = trial;
        }
    }
    quotient
}

fn project(b: &mut Ball, shot: &Shot, aim: u8, t: &Tables) {
    b.scene_depth = 0;
    let origin_x = shot.x >> 8;
    let ball_x = b.x >> 8;
    let dy = ((shot.y >> 8).wrapping_sub(b.y >> 8)) & MASK24;
    let dx = ball_x.wrapping_sub(origin_x) as u16;
    let within =
        |pixels: u8, sign: u8| (((pixels as u16 + 0x80) >> 8) as u8).wrapping_add(sign) == 0;
    if !within(middle(dy), (dy >> 16) as u8)
        || !within((dx >> 8) as u8, if ball_x < origin_x { 0xff } else { 0 })
    {
        return;
    }
    let (u, v) = rotate(dx, dy as u16, aim, t);
    let depth = middle(v) as u16 + 15;
    if ((depth >> 8) as u8).wrapping_add((v >> 16) as u8) != 0 {
        return;
    }
    let depth = depth as u8;
    let scale = divide((depth as u16) << 8 | (v as u8) as u16, 13) >> 2;
    let left = u & 0x8000 != 0;
    let across = (u as i16).unsigned_abs();
    if across & 0x4000 != 0 {
        return;
    }
    let offset = divide(across << 2, scale);
    if offset > 0x7f || (!left && offset > 0x6f) {
        return;
    }
    let lo = (b.height >> 16) as u8;
    let hi = (b.height >> 24) as u8;
    let lifted = if hi & 0x80 != 0 {
        0xff00 | (lo << 1) as u16
    } else {
        (hi as u16) << 9 | (lo as u16) << 1
    };
    let lifted = lifted.wrapping_mul(5);
    if lifted >> 8 >= 0x96 {
        return;
    }
    let lifted = lifted.wrapping_sub(0x1600) as i16;
    let rise = divide(lifted.unsigned_abs(), scale);
    let rise = if lifted < 0 {
        rise.wrapping_neg()
    } else {
        rise
    };
    if depth != 0 {
        b.scene_depth = depth;
        b.screen_x = if left {
            0x90 - offset as u8
        } else {
            0x90 + offset as u8
        };
        b.screen_y = 0x65u16.wrapping_sub(rise);
    }
}

// Only the behind-the-golfer view uses the distance, and only its low byte.
fn in_scene_distance(b: &Ball, shot: &Shot) -> bool {
    // The original readout retains its last value when Y wraps above the hole.
    let Some((x, y)) = b.readout_position else {
        return true;
    };
    let x = x.abs_diff((shot.x >> 16) as u8) as u32;
    let y = y.abs_diff((shot.y >> 16) as u16) as u32;
    let target = (x * x).wrapping_add(y * y) & MASK24;
    if target == 0 {
        return true;
    }
    let mut guess = 256u32;
    let mut step = 256;
    loop {
        let square = guess * guess;
        step >>= 1;
        if square == target || step == 0 {
            return (guess as u8) < 0x3d;
        }
        if target >= square {
            guess += step;
        } else {
            guess -= step;
        }
    }
}

fn switch_view(b: &mut Ball, shot: &Shot, cup: &Option<cup::Cup>, t: &Tables, frames: u16) {
    if b.landing_processed == 0 {
        if b.view == CUP_VIEW {
            if let Some(cup) = cup {
                cup.update_view(b, t);
            }
            return;
        }
        let rising = b.vz & 0x8000_0000 == 0;
        if b.view == BEHIND {
            if frames <= shot.frames_to_impact
                || (rising && b.scene_depth != 0 && in_scene_distance(b, shot))
            {
                return;
            }
        } else if rising {
            return;
        }
    }
    if b.in_green_box
        && b.lie != BUNKER
        && b.lie != WATER
        && (b.lie == GREEN || b.view & GREEN_VIEW != 0)
    {
        if b.view & GREEN_VIEW != 0 {
            if let Some(cup) = cup {
                cup.update_view(b, t);
            }
        } else {
            b.view = GREEN_VIEW;
        }
    } else {
        b.view = OVERHEAD;
    }
}

fn bounce_back(mut v: u32) -> u32 {
    if !negative(v) {
        v >>= 2;
    }
    v = v.wrapping_neg() & MASK24;
    if !negative(v) {
        v >>= 2;
    }
    v
}

fn step(b: &mut Ball, shot: &Shot, g: &Ground, t: &Tables, hi_lo: u8, putting: bool) {
    b.frame_counter = b.frame_counter.wrapping_add(1);
    if b.cup_slow_motion >= 0x80 && b.frame_counter & 3 != 0 {
        return;
    }
    let mut vx = b.vx;
    let mut vy = b.vy;
    if b.view == CUP_VIEW {
        vx = halve(vx);
        vy = halve(vy);
        if putting {
            vx = halve(vx);
            vy = halve(vy);
        }
    }
    b.x = b.x.wrapping_add(vx) & MASK24;
    b.y = b.y.wrapping_add(vy | (vy >> 16) << 24);
    if b.flagstick >= 0x80 {
        b.flagstick = 1;
        b.vx = halve(b.vx.wrapping_neg() & MASK24);
        b.vy = halve(b.vy.wrapping_neg() & MASK24);
    }
    if b.view == CUP_VIEW {
        let mask = if putting && (b.height >> 16) as u8 == 0 {
            3
        } else {
            1
        };
        if b.frame_counter & mask != 0 {
            return;
        }
    }

    b.vz = b.vz.wrapping_sub(0xe001);
    b.height = b.height.wrapping_add(b.vz);
    let landed = b.height & 0x8000_0000 != 0;
    if landed {
        b.height = 0;
    }
    let drag = |v| {
        if negative(v) {
            add(v, middle(v).wrapping_neg() as u32, false)
        } else {
            v - middle(v) as u32
        }
    };
    b.vx = drag(b.vx);
    b.vy = drag(b.vy);

    let x = b.pixel_x();
    let y = b.pixel_y();
    if b.view == BEHIND && x < 176 && y < 0x8000 {
        b.readout_position = Some((x, y));
    }
    if x >= 176 {
        b.lie = OUT;
        b.stop();
        return;
    }
    let lift = (b.height >> 23) as u8;
    let under = g.at(x, y);
    if b.view == OVERHEAD && lift < 0x0e {
        let above = g.at(x, y.wrapping_sub(lift as u16));
        b.observe(above);
        if above.attributes & 2 != 0 && under.attributes & 4 != 0 {
            b.tree_hit = b.tree_hit.wrapping_sub(1);
        }
    }
    b.observe(under);
    b.save_drop();
    if b.tree_hit != 0 {
        if !b.tree_hit_seen {
            b.tree_hit_seen = true;
            if b.tree_hit >= 0xcc {
                b.vx = 0;
                b.vy = 0;
                b.spin_x = 0;
                b.spin_y = 0;
            } else {
                b.vx = bounce_back(b.vx);
            }
        }
        b.vy = bounce_back(b.vy);
    }
    if b.previous_lie == BUNKER
        && b.lie != BUNKER
        && b.bunker_frames >= 3
        && b.height >> 24 == 0
        && b.bunker_exit_armed
    {
        b.bunker_exit_armed = false;
        if shot.club == PUTTER
            || shot.club < 6
            || (shot.power >= 0x18 && (0xa8..=0xff).contains(&b.screen_y))
        {
            b.x = b.bunker_x;
            b.y = b.bunker_y;
            if b.view == BEHIND && b.pixel_x() < 176 && b.pixel_y() < 0x8000 {
                b.readout_position = Some((b.pixel_x(), b.pixel_y()));
            }
            b.observe(g.at(b.pixel_x(), b.pixel_y()));
            b.height = 0;
            b.lie = BUNKER;
            b.stop();
            return;
        }
    }
    b.previous_lie = b.lie;
    if b.lie == BUNKER {
        b.bunker_x = b.x;
        b.bunker_y = b.y;
        b.bunker_frames = b.bunker_frames.wrapping_add(1);
    } else {
        b.bunker_frames = 0;
    }
    if landed {
        landing::contact(b, shot, t, hi_lo);
    } else {
        b.landing_processed = 0;
        air_frame(b);
    }
}

/// Play a batch of calm shots on one hole, with an optional pin.
///
/// # Safety
/// Buffers must be valid and aligned for the lengths specified, shot and terrain
/// codes must be in range for the ROM tables, and rests must not overlap inputs.
/// When supplied, scene_inputs has one entry per shot, and each non-null
/// scene pointer addresses a 64 KiB image held for the duration of the call.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn simulate_shots(
    t: &Tables,
    pixels: *const Terrain,
    height: usize,
    uniform: Option<&Terrain>,
    launch_terrain: Option<&Terrain>,
    shots: *const Shot,
    count: usize,
    scene_inputs: *const SceneInput,
    pin: u32,
    rests: *mut Rest,
) -> bool {
    use std::slice;
    let (ground, shots, rests) = unsafe {
        (
            Ground {
                pixels: slice::from_raw_parts(pixels, height * 176),
                uniform,
            },
            slice::from_raw_parts(shots, count),
            slice::from_raw_parts_mut(rests, count),
        )
    };
    let scenes = if scene_inputs.is_null() {
        None
    } else {
        Some(unsafe { slice::from_raw_parts(scene_inputs, count) })
    };
    for (i, (shot, result)) in shots.iter().zip(rests).enumerate() {
        let scene_input = scenes.map(|scenes| &scenes[i]);
        let scene_aim = scene_input.map_or(shot.aim, |scene| scene.aim);
        let memory = scene_input.and_then(|scene| unsafe { scene.memory.as_ref() });
        let terrain = launch_terrain
            .copied()
            .unwrap_or_else(|| ground.at((shot.x >> 16) as u8, (shot.y >> 16) as u16));
        let putting = terrain.lie == GREEN;
        if shot.club > PUTTER
            || shot.speed >= 3
            || shot.power > 0x38
            || shot.bunker_depth >= 3
            || terrain.rough_depth >= 2
        {
            return false;
        }
        let cup = (pin != u32::MAX).then_some(cup::Cup {
            x: pin as u16,
            y: (pin >> 16) as u16,
            aim: shot.aim,
            putting,
        });
        let hi_lo = if shot.club == PUTTER || shot.hi_lo == 0 {
            0
        } else {
            let step = t.club_hi_lo[shot.club as usize];
            if shot.hi_lo < 0 {
                step.wrapping_neg()
            } else {
                step
            }
        };
        let mut ball = launch(shot, terrain, t, hi_lo);
        switch_view(&mut ball, shot, &cup, t, 0);
        for frames in 1..=5000 {
            if ball.stopped {
                break;
            }
            step(&mut ball, shot, &ground, t, hi_lo, putting && cup.is_some());
            if ball.view == BEHIND {
                project(&mut ball, shot, scene_aim, t);
                if let Some(memory) = memory.filter(|_| ball.scene_depth != 0) {
                    ball.tree_hit = scene::collide(
                        memory,
                        ball.screen_x,
                        ball.screen_y,
                        ball.scene_depth,
                        ball.tree_hit,
                    );
                }
            }
            switch_view(&mut ball, shot, &cup, t, frames);
        }
        *result = Rest {
            x: ball.x,
            y: ball.y,
            drop_x: ball.drop_x,
            drop_y: ball.drop_y,
            lie: ball.lie,
            bunker_depth: ball.bunker_depth,
            holed: ball.holed as u8,
            stopped: ball.stopped as u8,
        };
    }
    true
}
