import * as channel from "./channel.ts";

export interface RecapLink {
    message_id: number;
    url: string;
}

export interface RecapBullet {
    text: string;
    link?: RecapLink;
}

export interface RecapSection {
    title: string;
    bullets: RecapBullet[];
}

export interface RecapData {
    total_unread: number;
    sections: RecapSection[];
    error?: boolean;
    msg?: string;
}

let recap_data: RecapData | null = null;

export async function fetch_recap(): Promise<RecapData> {
    try {
        const response = await channel.get({
            url: "/json/recap",
        });

        recap_data = response as RecapData;
        return recap_data;
    } catch (error) {
        console.error("Error fetching recap:", error);
        return {
            total_unread: 0,
            sections: [],
            error: true,
            msg: "Unable to generate recap right now.",
        };
    }
}

export function get_recap(): RecapData | null {
    return recap_data;
}

export function get_total_unread(): number {
    return recap_data?.total_unread ?? 0;
}
