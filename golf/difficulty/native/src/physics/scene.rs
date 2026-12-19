//! Behind-the-golfer collision sampling (LE9C8), using the scene built in Python.

pub(super) type Memory = [u8; 0x10000];

const DEPTH_MAP: u16 = 0x7ae6;
const TILE_MAP: u16 = 0x77e6;
const ROW_OFFSETS: u16 = 0xe789;
const TREE_MASKS: u16 = 0xeaac;
const OBJECT_MASKS: u16 = 0xea7c;

fn read(memory: &Memory, address: u16) -> u8 {
    memory[address as usize]
}

pub(super) fn collide(memory: &Memory, x: u8, y: u16, depth: u8, mut hit: u8) -> u8 {
    if y >= 0x100 {
        return hit;
    }
    let probe_y = (y as u8).wrapping_add(3);
    let offset = ROW_OFFSETS + ((probe_y as u16 >> 2) & 0xfe);
    let row = u16::from_le_bytes([read(memory, offset), read(memory, offset + 1)]);
    let mut depth_address = DEPTH_MAP.wrapping_add(row);
    let tile_address = TILE_MAP.wrapping_add(row);
    let mut sample = |x: u8| {
        let column = (x >> 3) as u16;
        let tile_depth = read(memory, depth_address.wrapping_add(column));
        if tile_depth == 0xff {
            return;
        }
        let gap = tile_depth.wrapping_sub(depth).wrapping_sub(1);
        if gap < 3 || tile_depth <= depth {
            let tile = read(memory, tile_address.wrapping_add(column));
            // A foreground tile can redirect the depth pointer even though it
            // only hides the sprite. The second sample uses that new pointer.
            let covered = covers(memory, tile, x & 7, probe_y & 7, &mut depth_address);
            if gap < 3 {
                hit = if covered { tile } else { 0 };
            }
        }
    };
    if y >= 0x70 {
        sample(x.wrapping_sub(3));
        sample(x.wrapping_add(3));
    } else {
        sample(x);
    }
    hit
}

fn covers(memory: &Memory, tile: u8, pixel: u8, row: u8, depth_address: &mut u16) -> bool {
    let shift = 7 - pixel;
    if tile >= 0xcf {
        *depth_address = TREE_MASKS;
        let mask = TREE_MASKS + (u16::from(tile - 0xcf) << 4 | u16::from(row));
        let low = (read(memory, mask) >> shift) & 1;
        let high = (read(memory, mask + 8) >> shift) & 1;
        return (low | high << 1) < 3;
    }
    *depth_address = OBJECT_MASKS;
    if tile >= 0xcc {
        return false;
    }
    let mut index = tile.wrapping_sub(0xc0);
    if index >= 6 {
        index -= 6;
    }
    let mask = OBJECT_MASKS + (u16::from(index) << 3 | u16::from(row));
    (read(memory, mask) >> shift) & 1 != 0
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn foreground_pixel_redirects_the_second_depth_read() {
        let mut memory = [0xff; 0x10000];
        let row_offset = (ROW_OFFSETS + ((0x73 >> 2) & 0xfe)) as usize;
        memory[row_offset..row_offset + 2].fill(0);
        memory[DEPTH_MAP as usize] = 19;
        memory[TILE_MAP as usize] = 0xcf;
        memory[TILE_MAP as usize + 1] = 0xd0;
        memory[TREE_MASKS as usize + 1] = 21;
        let second_tile_mask = TREE_MASKS as usize + 16 + 3;
        memory[second_tile_mask] = 0;
        memory[second_tile_mask + 8] = 0;
        assert_eq!(collide(&memory, 8, 0x70, 20, 0), 0xd0);
    }
}
