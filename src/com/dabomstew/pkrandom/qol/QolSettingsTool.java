package com.dabomstew.pkrandom.qol;

/*----------------------------------------------------------------------------*/
/*--  QolSettingsTool.java - turns misc tweaks on in a settings file, for   --*/
/*--                         use with the command-line randomizer.          --*/
/*--                                                                        --*/
/*--  The custom code written here is licensed under the terms of the GPL   --*/
/*--  (see MiscTweak.java for the full notice).                             --*/
/*----------------------------------------------------------------------------*/

import com.dabomstew.pkrandom.MiscTweak;
import com.dabomstew.pkrandom.Settings;

import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Usage:
 * <pre>
 *   java -cp PokeRandoZX-qol.jar com.dabomstew.pkrandom.qol.QolSettingsTool IN.rnqs|- OUT.rnqs TWEAK...
 *   java -cp PokeRandoZX-qol.jar com.dabomstew.pkrandom.qol.QolSettingsTool --list
 * </pre>
 * IN.rnqs is a settings file saved from the randomizer window (any UPR ZX 4.6.1
 * build, including the official one); "-" starts from default settings. TWEAK
 * names are the MiscTweak constant names, e.g. PHYSICAL_SPECIAL_SPLIT.
 */
public final class QolSettingsTool {

    private QolSettingsTool() {
    }

    public static void main(String[] args) throws Exception {
        Map<String, MiscTweak> tweaks = tweaksByName();
        if (args.length == 1 && args[0].equals("--list")) {
            tweaks.forEach((name, t) -> System.out.printf("%-28s %s%n", name, t.getTweakName()));
            return;
        }
        if (args.length < 3) {
            System.err.println("Usage: QolSettingsTool IN.rnqs|- OUT.rnqs TWEAK...   (or --list)");
            System.exit(1);
        }
        Settings settings;
        if (args[0].equals("-")) {
            settings = new Settings();
            // The window normally fills these in; Settings.toString() requires them.
            settings.setSelectedEXPCurve(com.dabomstew.pkrandom.pokemon.ExpCurve.MEDIUM_FAST);
            settings.setRomName("");
        } else {
            try (FileInputStream in = new FileInputStream(args[0])) {
                settings = Settings.read(in);
            }
        }
        int mask = settings.getCurrentMiscTweaks();
        for (int i = 2; i < args.length; i++) {
            MiscTweak t = tweaks.get(args[i].toUpperCase());
            if (t == null) {
                System.err.println("Unknown tweak " + args[i] + ". Use --list to see the names.");
                System.exit(1);
            }
            mask |= t.getValue();
            System.out.println("enabled: " + t.getTweakName());
        }
        settings.setCurrentMiscTweaks(mask);
        try (FileOutputStream out = new FileOutputStream(args[1])) {
            settings.write(out);
        }
        System.out.println("wrote " + args[1]);
    }

    static Map<String, MiscTweak> tweaksByName() throws IllegalAccessException {
        Map<String, MiscTweak> result = new LinkedHashMap<>();
        for (Field f : MiscTweak.class.getFields()) {
            if (Modifier.isStatic(f.getModifiers()) && f.getType() == MiscTweak.class) {
                result.put(f.getName(), (MiscTweak) f.get(null));
            }
        }
        return result;
    }
}
